"""
Risk manager for TradeOS Futures.
Hard rules enforcer — all checks are in-memory, no DB during execution.
Risk is calculated in ticks, points, and dollars using instrument registry.
"""

import logging
from dataclasses import dataclass
from datetime import time
from typing import Optional

from engine.domain.enums import ExitReason

logger = logging.getLogger(__name__)


@dataclass
class RiskCheckResult:
    allowed: bool
    reason: Optional[str] = None


@dataclass
class ExitSignal:
    reason: ExitReason
    details: str = ""


class RiskManager:
    """
    Enforces hard risk rules during execution.
    All checks are constant-time, in-memory — no AI, no DB during market hours.
    """

    def __init__(self, settings, instrument_registry=None):
        self.settings = settings
        self.registry = instrument_registry
        self.daily_halt = False
        self.session_pnl = 0.0
        self.session_pnl_ticks = 0
        self.consecutive_losses = 0
        self.trade_count = 0
        self._filled_setups: set[str] = set()
        self._open_positions: int = 0
        self._positions_per_instrument: dict[str, int] = {}

    def reset_for_new_session(self) -> None:
        """Reset session-level state."""
        self.daily_halt = False
        self.session_pnl = 0.0
        self.session_pnl_ticks = 0
        self.consecutive_losses = 0
        self.trade_count = 0
        self._filled_setups.clear()
        self._open_positions = 0
        self._positions_per_instrument.clear()

    def check_entry_allowed(
        self,
        session_id: int,
        setup_id: str,
        instrument_root: str,
        proposed_qty: int,
        current_time: time,
        phase: str = None,
    ) -> RiskCheckResult:
        """
        Check if a new entry is allowed. In-memory only.
        Returns RiskCheckResult with allowed=False and reason if blocked.
        """
        # 1. Daily halt
        if self.daily_halt:
            return RiskCheckResult(False, "daily_halt_active")

        # 2. Daily loss cap
        if abs(self.session_pnl) >= self.settings.MAX_DAILY_LOSS:
            return RiskCheckResult(False, f"daily_loss_cap_reached: {self.session_pnl}")

        # 3. Session loss cap
        if abs(self.session_pnl) >= self.settings.MAX_SESSION_LOSS:
            return RiskCheckResult(False, f"session_loss_cap_reached: {self.session_pnl}")

        # 4. Consecutive loss gate
        if self.consecutive_losses >= self.settings.MAX_CONSECUTIVE_LOSSES:
            return RiskCheckResult(False, f"consecutive_losses: {self.consecutive_losses}")

        # 5. Duplicate setup
        if setup_id in self._filled_setups:
            return RiskCheckResult(False, f"duplicate_setup: {setup_id}")

        # 6. Max concurrent positions
        if self._open_positions >= self.settings.MAX_CONCURRENT_POSITIONS:
            return RiskCheckResult(False, f"max_positions: {self._open_positions}")

        # 7. Max positions per instrument
        instrument_count = self._positions_per_instrument.get(instrument_root, 0)
        if instrument_count >= self.settings.MAX_POSITIONS_PER_INSTRUMENT:
            return RiskCheckResult(False, f"max_per_instrument: {instrument_root}={instrument_count}")

        # 8. Max daily trades
        if self.trade_count >= self.settings.MAX_DAILY_TRADES:
            return RiskCheckResult(False, f"max_daily_trades: {self.trade_count}")

        # 9. Quantity validation
        if proposed_qty < 1:
            return RiskCheckResult(False, "invalid_qty: must be positive integer")

        # 10. Phase-based size limit
        if self.registry:
            effective_phase = phase or self.settings.BOT_PHASE
            max_size = self.registry.max_size_for_phase(instrument_root, effective_phase)
            if proposed_qty > max_size:
                return RiskCheckResult(False, f"phase_size_limit: {proposed_qty} > {max_size}")

        return RiskCheckResult(True)

    def record_position_opened(self, setup_id: str, instrument_root: str) -> None:
        """Single authoritative method: record a new position opened."""
        self._filled_setups.add(setup_id)
        self._open_positions += 1
        self.trade_count += 1
        self._positions_per_instrument[instrument_root] = (
            self._positions_per_instrument.get(instrument_root, 0) + 1
        )

    def record_position_closed(self, instrument_root: str, pnl: float = 0.0) -> None:
        """Single authoritative method: record a position closed."""
        self._open_positions = max(0, self._open_positions - 1)
        count = self._positions_per_instrument.get(instrument_root, 0)
        self._positions_per_instrument[instrument_root] = max(0, count - 1)
        self.session_pnl += pnl
        if pnl < 0:
            self.consecutive_losses += 1
        else:
            self.consecutive_losses = 0

    async def load_halt_state(self, session_date, halt_manager) -> None:
        """Load halt state from DB on startup."""
        halted = await halt_manager.is_halted(session_date)
        self.daily_halt = halted
