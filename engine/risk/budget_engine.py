"""
Risk Budget Engine for TradeOS Futures.
Tick-based sizing grounded in instrument economics.
Can only REDUCE risk below hardcoded caps, never override them upward.
Deducts estimated commissions and slippage before evaluating trade utility.
"""

import logging
import math
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Optional

from engine.domain.enums import AllocationDecision, BudgetMode

logger = logging.getLogger(__name__)

# Default commission per contract per side (round-turn = 2x)
DEFAULT_COMMISSION_PER_CONTRACT = 2.25
# Default slippage assumption in ticks
DEFAULT_SLIPPAGE_TICKS = 1


@dataclass
class BudgetDecision:
    """Output of session-level budget computation."""
    session_budget_total: float
    session_budget_remaining: float
    budget_mode: str = "normal"  # normal | reduced | defensive | blocked
    max_loss_per_trade: float = 0.0
    max_qty_per_trade: int = 0
    reason: str = ""


@dataclass
class AllocationResult:
    """Output of trade-level allocation scoring."""
    decision: str = "skip"  # allocate_full | allocate_half | allocate_probe | skip
    allocated_qty: int = 0
    max_loss_dollars: float = 0.0
    commission_estimate: float = 0.0
    net_risk_dollars: float = 0.0
    score: float = 0.0
    reason: str = ""


class RiskBudgetEngine:
    """
    Session-level and trade-level risk budgeting.
    All sizing derives from instrument tick economics — never hardcoded.
    """

    def __init__(self, settings, instrument_registry):
        self.settings = settings
        self.registry = instrument_registry
        self._session_budget_total: float = 0.0
        self._session_budget_used: float = 0.0
        self._trade_count: int = 0
        self._skip_count: int = 0

    def reset_for_session(self, account_equity: Optional[float] = None) -> None:
        """Reset budget state for a new session."""
        self._session_budget_total = self.settings.MAX_DAILY_LOSS
        self._session_budget_used = 0.0
        self._trade_count = 0
        self._skip_count = 0

    def compute_session_budget(
        self,
        account_equity: float,
        current_drawdown: float = 0.0,
        market_state_mode: str = "full",
        bot_health_tier: str = "healthy",
        consecutive_losses: int = 0,
    ) -> BudgetDecision:
        """
        Compute session-level risk budget.
        Starts from MAX_DAILY_LOSS and reduces based on conditions.
        Never increases above the hard cap.
        """
        base_budget = min(self.settings.MAX_DAILY_LOSS, account_equity * 0.02)  # Max 2% of equity
        budget = base_budget

        mode = "normal"
        reasons = []

        # Reduce for market state
        if market_state_mode == "reduced":
            budget *= 0.7
            mode = "reduced"
            reasons.append("market_state_reduced")
        elif market_state_mode == "defensive":
            budget *= 0.4
            mode = "defensive"
            reasons.append("market_state_defensive")
        elif market_state_mode == "blocked":
            budget = 0
            mode = "blocked"
            reasons.append("market_state_blocked")

        # Reduce for bot health
        if bot_health_tier == "degraded":
            budget *= 0.6
            if mode == "normal":
                mode = "reduced"
            reasons.append("bot_health_degraded")
        elif bot_health_tier in ("critical", "emergency"):
            budget = 0
            mode = "blocked"
            reasons.append(f"bot_health_{bot_health_tier}")

        # Reduce for drawdown
        if current_drawdown > 0:
            drawdown_pct = current_drawdown / base_budget if base_budget > 0 else 0
            if drawdown_pct > 0.5:
                budget *= 0.5
                if mode == "normal":
                    mode = "reduced"
                reasons.append("drawdown_over_50pct")
            elif drawdown_pct > 0.3:
                budget *= 0.7
                reasons.append("drawdown_over_30pct")

        # Reduce for consecutive losses
        if consecutive_losses >= 3:
            budget *= 0.5
            if mode == "normal":
                mode = "defensive"
            reasons.append(f"consecutive_losses_{consecutive_losses}")

        remaining = max(0, budget - self._session_budget_used)

        self._session_budget_total = budget
        decision = BudgetDecision(
            session_budget_total=round(budget, 2),
            session_budget_remaining=round(remaining, 2),
            budget_mode=mode,
            max_loss_per_trade=round(remaining * 0.4, 2),  # No single trade > 40% of remaining
            max_qty_per_trade=0,  # Computed per-trade with instrument context
            reason="; ".join(reasons) if reasons else "normal",
        )

        logger.info(
            "Session budget: total=%.2f remaining=%.2f mode=%s",
            decision.session_budget_total, decision.session_budget_remaining, decision.budget_mode,
        )
        return decision

    def compute_trade_allocation(
        self,
        instrument_root: str,
        stop_distance_ticks: int,
        playbook_confidence: float = 0.5,
        state_confidence: float = 0.5,
        spread_quality: str = "healthy",
        session_budget_remaining: Optional[float] = None,
        phase: Optional[str] = None,
    ) -> AllocationResult:
        """
        Compute trade-level allocation: how many contracts, at what risk.
        Deducts commission and expected slippage before evaluating utility.
        """
        spec = self.registry.get(instrument_root)
        if not spec:
            return AllocationResult(decision="skip", reason=f"unknown_instrument:{instrument_root}")

        tick_value = float(spec.tick_value)
        remaining = session_budget_remaining if session_budget_remaining is not None else (
            self._session_budget_total - self._session_budget_used
        )

        if remaining <= 0:
            return AllocationResult(decision="skip", reason="no_budget_remaining")

        if stop_distance_ticks <= 0:
            return AllocationResult(decision="skip", reason="invalid_stop_distance")

        # Max loss per trade (40% of remaining budget)
        max_loss = remaining * 0.4

        # Risk per contract = (stop_ticks + slippage_ticks) * tick_value + commission
        slippage_cost = DEFAULT_SLIPPAGE_TICKS * tick_value
        stop_cost = stop_distance_ticks * tick_value
        commission_rt = DEFAULT_COMMISSION_PER_CONTRACT * 2  # Round-trip
        risk_per_contract = stop_cost + slippage_cost + commission_rt

        if risk_per_contract <= 0:
            return AllocationResult(decision="skip", reason="zero_risk_per_contract")

        # Max qty from budget
        max_qty_budget = int(max_loss / risk_per_contract)

        # Max qty from phase
        phase_str = phase or self.settings.BOT_PHASE
        max_qty_phase = self.registry.max_size_for_phase(instrument_root, phase_str)

        # Final qty = min of budget-derived and phase-limited
        raw_qty = min(max_qty_budget, max_qty_phase)
        raw_qty = max(0, raw_qty)

        if raw_qty == 0:
            return AllocationResult(
                decision="skip",
                reason=f"qty_zero: budget_max={max_qty_budget} phase_max={max_qty_phase}",
                commission_estimate=0,
            )

        # Score: weighted combination of confidence signals
        score = (playbook_confidence * 0.4) + (state_confidence * 0.3) + (0.3 if spread_quality == "healthy" else 0.1)

        # Spread quality adjustment
        if spread_quality == "wide":
            raw_qty = max(1, raw_qty - 1)
            score *= 0.8
        elif spread_quality == "unstable":
            return AllocationResult(decision="skip", reason="spread_unstable")

        # Allocation decision based on score
        if score >= 0.7:
            decision = "allocate_full"
            qty = raw_qty
        elif score >= 0.5:
            decision = "allocate_half"
            qty = max(1, raw_qty // 2)
        elif score >= 0.3:
            decision = "allocate_probe"
            qty = 1
        else:
            decision = "skip"
            qty = 0

        commission_est = qty * commission_rt
        net_risk = (qty * stop_cost) + (qty * slippage_cost) + commission_est

        result = AllocationResult(
            decision=decision,
            allocated_qty=qty,
            max_loss_dollars=round(qty * risk_per_contract, 2),
            commission_estimate=round(commission_est, 2),
            net_risk_dollars=round(net_risk, 2),
            score=round(score, 3),
            reason=f"score={score:.2f} budget_max={max_qty_budget} phase_max={max_qty_phase}",
        )

        logger.info(
            "Allocation: %s %s qty=%d risk=$%.2f (stop=%dt slippage=%dt commission=$%.2f) score=%.2f",
            instrument_root, decision, qty, net_risk, stop_distance_ticks,
            DEFAULT_SLIPPAGE_TICKS, commission_est, score,
        )
        return result

    def record_trade(self, risk_dollars: float) -> None:
        """Record a trade's risk against the session budget."""
        self._session_budget_used += risk_dollars
        self._trade_count += 1

    def record_skip(self) -> None:
        """Record a skipped trade."""
        self._skip_count += 1

    @property
    def session_budget_remaining(self) -> float:
        return max(0, self._session_budget_total - self._session_budget_used)

    @property
    def trade_count(self) -> int:
        return self._trade_count

    @property
    def skip_count(self) -> int:
        return self._skip_count
