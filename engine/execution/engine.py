"""
Main execution engine for TradeOS Futures.
Deterministic, zero AI calls. Runs during RTH (09:30–16:00 ET).
Wires: market state → playbook resolver → trigger evaluation → budget allocation
       → order routing → bracket management → position monitoring → exits.
"""

import asyncio
import json
import logging
from datetime import date, datetime, time
from typing import Optional

import pytz

from engine.config import Settings
from engine.domain.enums import DecisionType, ExitReason
from engine.domain.ai_policy import AIBlackoutError
from engine.execution.trigger_evaluator import PriceHistory, TriggerEvaluator
from engine.execution.partials_manager import PartialsManager, ExitLevelConfig
from engine.execution.order_router import FuturesOrderRouter
from engine.execution.bracket_manager import BracketManager
from engine.execution.reconcile import ReconciliationService
from engine.risk.risk_manager import RiskManager
from engine.risk.budget_engine import RiskBudgetEngine
from engine.risk.skip_tracker import SkipTracker

logger = logging.getLogger(__name__)

_ai_blackout_active = False


def ai_blackout_guard():
    if _ai_blackout_active:
        raise AIBlackoutError("AI calls blocked during execution engine operation")


class FuturesExecutionEngine:
    """
    Core execution loop for futures. Runs during RTH.
    No Claude calls anywhere in this module.
    """

    def __init__(
        self,
        settings: Settings,
        broker_adapter,
        market_data_adapter,
        instrument_registry,
        rollover_service,
        market_state_service,
        playbook_resolver,
        risk_manager: RiskManager,
        budget_engine: RiskBudgetEngine,
        order_router: FuturesOrderRouter,
        bracket_manager: BracketManager,
        reconciliation: ReconciliationService,
        skip_tracker: SkipTracker,
        db_pool,
    ):
        self.settings = settings
        self.broker = broker_adapter
        self.data = market_data_adapter
        self.registry = instrument_registry
        self.rollover = rollover_service
        self.state_svc = market_state_service
        self.resolver = playbook_resolver
        self.risk = risk_manager
        self.budget = budget_engine
        self.router = order_router
        self.brackets = bracket_manager
        self.reconcile = reconciliation
        self.skip_tracker = skip_tracker
        self.db_pool = db_pool
        self.tz = pytz.timezone(settings.TIMEZONE)

        self.trigger_eval = TriggerEvaluator()
        self.partials = PartialsManager()

        self._plan = None
        self._price_histories: dict[str, PriceHistory] = {}
        self._session_date: Optional[date] = None
        self._session_id: Optional[int] = None
        self._running = False
        self._monitor_task: Optional[asyncio.Task] = None

    async def start(self, session_date: date) -> None:
        """Start the execution engine at RTH open."""
        global _ai_blackout_active

        logger.info("Execution engine starting for %s", session_date)
        _ai_blackout_active = True
        self._session_date = session_date
        self._running = True

        # Resolve session ID
        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT id FROM daily_sessions WHERE session_date = $1", session_date
            )
        if not row:
            logger.error("No daily_session for %s — aborting", session_date)
            _ai_blackout_active = False
            return
        self._session_id = row["id"]

        # Reset risk state
        self.risk.reset_for_new_session()
        self.budget.reset_for_session()
        self.skip_tracker.reset()

        # Reconcile positions
        recon = await self.reconcile.reconcile_positions(self._session_id)
        if recon.has_issues:
            logger.error("Reconciliation issues — engine starting in restricted mode")

        # Initialize price histories for default instruments
        instruments = self.settings.DEFAULT_INSTRUMENTS.split(",")
        for root in instruments:
            self._price_histories[root.strip()] = PriceHistory()

        # Subscribe to market data
        if self.data:
            for root in instruments:
                root = root.strip()
                contract = self.rollover.get_active_contract(root)
                if contract:
                    await self.data.subscribe_quotes(
                        [contract],
                        lambda q, r=root: self._on_quote(r, q),
                    )

        # Start position monitor loop
        self._monitor_task = asyncio.create_task(self._position_monitor_loop())

        logger.info(
            "Execution engine started: session=%d instruments=%s",
            self._session_id, instruments,
        )

    async def stop(self) -> None:
        """Stop the execution engine."""
        global _ai_blackout_active
        self._running = False

        if self._monitor_task:
            self._monitor_task.cancel()
            try:
                await self._monitor_task
            except asyncio.CancelledError:
                pass

        # Persist skip tracker
        if self._session_id:
            await self.skip_tracker.persist_to_db(self._session_id)

        _ai_blackout_active = False
        logger.info("Execution engine stopped")

    def _on_quote(self, instrument_root: str, quote: dict) -> None:
        """Handle market data quote — drives trigger evaluation."""
        price = quote.get("last") or quote.get("mid")
        if not price:
            return

        history = self._price_histories.get(instrument_root)
        if history:
            history.add_tick(price, datetime.now(self.tz))

        # Feed into market state service
        if self.state_svc:
            self.state_svc.update_live_data(instrument_root, quote)

    async def evaluate_setups(self, instrument_root: str, price: float) -> None:
        """Evaluate all plan setups for a given instrument on new price."""
        if not self._plan or not self._running:
            return
        if self.risk.daily_halt:
            return
        if self.reconcile.entries_frozen:
            return

        # Check market state allows trading
        if self.state_svc and self.state_svc.is_blocked():
            return

        now = datetime.now(self.tz).time()
        history = self._price_histories.get(instrument_root)
        if not history:
            return

        # Get current context for resolver
        current_regime = self.state_svc.current_regime if self.state_svc else "transitional"
        session_tag = None
        if hasattr(self, 'session_calendar') and self.session_calendar:
            session_tag = self.session_calendar.get_current_session_tag()

        for setup in self._plan.setups:
            if setup.filled or setup.instrument_root != instrument_root:
                continue

            # Check playbook eligibility
            if setup.playbook_code:
                elig = self.resolver.resolve(
                    current_regime=current_regime,
                    session_tag=session_tag,
                )
                eligible_codes = {e["playbook_code"] for e in elig["eligible"]}
                if setup.playbook_code not in eligible_codes:
                    continue

            # Evaluate trigger
            result = self.trigger_eval.evaluate(setup, history, price, now)
            if not result.triggered:
                continue

            logger.info("TRIGGER FIRED: %s at %.2f", setup.id, price)
            await self._attempt_entry(setup, price, instrument_root)

    async def _attempt_entry(self, setup, price: float, instrument_root: str) -> None:
        """Attempt entry after trigger fires."""
        now = datetime.now(self.tz).time()
        contract = self.rollover.get_active_contract(instrument_root)
        if not contract:
            logger.warning("No active contract for %s — skipping", instrument_root)
            self.skip_tracker.record_skip(setup.id, instrument_root, "contract_stale")
            return

        # Risk check
        risk_result = self.risk.check_entry_allowed(
            self._session_id, setup.id, instrument_root, setup.base_qty, now,
        )
        if not risk_result.allowed:
            logger.info("Risk blocked %s: %s", setup.id, risk_result.reason)
            self.skip_tracker.record_skip(setup.id, instrument_root, risk_result.reason)
            await self._write_decision(setup.id, "skip", instrument_root, contract, price,
                                       rationale=f"risk_blocked: {risk_result.reason}",
                                       skip_reason=risk_result.reason)
            return

        # Budget allocation
        alloc = self.budget.compute_trade_allocation(
            instrument_root=instrument_root,
            stop_distance_ticks=setup.stop_ticks,
            playbook_confidence=0.6,  # TODO: from playbook stats
            state_confidence=self.state_svc.latest_decision.confidence if self.state_svc and self.state_svc.latest_decision else 0.5,
        )
        if alloc.decision == "skip":
            logger.info("Budget skip %s: %s", setup.id, alloc.reason)
            self.skip_tracker.record_skip(setup.id, instrument_root, "blocked_by_risk_budget",
                                          details=alloc.reason)
            await self._write_decision(setup.id, "skip", instrument_root, contract, price,
                                       rationale=f"budget_skip: {alloc.reason}",
                                       skip_reason="blocked_by_risk_budget")
            return

        qty = alloc.allocated_qty

        # Write entry decision BEFORE submitting order
        spec = self.registry.get(instrument_root)
        tick_size = float(spec.tick_size) if spec else 0.25

        stop_price = (price - setup.stop_ticks * tick_size) if setup.side == "long" else (price + setup.stop_ticks * tick_size)
        target_price = (price + setup.target_ticks * tick_size) if setup.side == "long" else (price - setup.target_ticks * tick_size)

        decision_id = await self._write_decision(
            setup.id, "entry", instrument_root, contract, price,
            side=setup.side,
            sizing={"qty": qty, "allocation": alloc.decision, "commission_est": alloc.commission_estimate},
            rationale=f"trigger_fired at {price}, {alloc.decision} qty={qty}",
        )

        # Submit bracket order
        bracket = await self.brackets.create_bracket(
            session_id=self._session_id,
            decision_id=decision_id,
            setup_id=setup.id,
            instrument_root=instrument_root,
            contract_symbol=contract,
            side=setup.side,
            qty=qty,
            entry_type="market",
            entry_price=None,
            stop_price=stop_price,
            target_price=target_price,
            session_date=self._session_date,
        )

        if bracket.state == "active":
            logger.info("Entry submitted: %s %s x%d bracket=%s", setup.id, instrument_root, qty, bracket.group_id)
            self.risk.mark_setup_filled(setup.id)
            self.risk.track_position_opened(instrument_root)
            self.budget.record_trade(alloc.net_risk_dollars)
            self.skip_tracker.record_trade()
        else:
            logger.warning("Entry failed: %s — %s", setup.id, bracket.state)

    async def _position_monitor_loop(self) -> None:
        """Monitor open positions for exit conditions."""
        while self._running:
            try:
                await self._check_exits()
                await asyncio.sleep(1)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Position monitor error: %s", e)
                await asyncio.sleep(1)

    async def _check_exits(self) -> None:
        """Check all open positions for partial and full exit conditions."""
        if not self._running:
            return

        now = datetime.now(self.tz).time()

        # Force flatten at RTH close if FLAT_BY_EOD
        if self.settings.FLAT_BY_EOD and now >= time(16, 0):
            await self._force_flatten_all("rth_close_flat_by_eod")
            return

        # Check each active bracket for partials
        for bracket in self.brackets.active_brackets:
            if bracket.remaining_qty <= 0:
                continue
            # TODO: Check partial exit levels against current price
            # TODO: Check time stops

    async def _force_flatten_all(self, reason: str) -> None:
        """Force flatten all open positions."""
        logger.warning("FORCE FLATTEN ALL — %s", reason)
        self._running = False

        async with self.db_pool.acquire() as conn:
            positions = await conn.fetch(
                """SELECT id, contract_symbol, instrument_root, side, remaining_quantity, session_id
                   FROM positions
                   WHERE exit_time IS NULL AND remaining_quantity > 0"""
            )

        for pos in positions:
            try:
                exit_side = "short" if pos["side"] == "long" else "long"
                decision_id = await self._write_decision(
                    f"pos-{pos['id']}", "exit", pos["instrument_root"],
                    pos["contract_symbol"], 0,
                    side=exit_side, rationale=f"force_flatten: {reason}",
                )
                await self.router.submit_exit(
                    session_id=pos["session_id"],
                    decision_id=decision_id,
                    position_id=pos["id"],
                    instrument_root=pos["instrument_root"],
                    contract_symbol=pos["contract_symbol"],
                    side=exit_side,
                    qty=pos["remaining_quantity"],
                    exit_reason="force_close",
                )
            except Exception as e:
                logger.error("Force flatten failed for position %d: %s", pos["id"], e)

    async def _write_decision(
        self, setup_id, decision_type, instrument_root, contract_symbol,
        trigger_price, side=None, sizing=None, rationale=None, skip_reason=None,
    ) -> int:
        """Write trade_decisions row. Returns decision ID."""
        snapshot_id = self.state_svc.latest_snapshot_id if self.state_svc else None
        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(
                """INSERT INTO trade_decisions
                   (session_id, setup_id, decision_type, instrument_root, contract_symbol,
                    side, trigger_price, sizing, rationale, skip_reason,
                    market_state_snapshot_id)
                   VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)
                   RETURNING id""",
                self._session_id, setup_id, decision_type, instrument_root,
                contract_symbol, side, trigger_price,
                json.dumps(sizing) if sizing else None,
                rationale, skip_reason, snapshot_id,
            )
        return row["id"]
