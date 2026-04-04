"""
Exposure tracking for TradeOS Futures — in-memory position state.
"""

import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class OpenPositionState:
    instrument_root: str
    contract_symbol: str
    side: str
    quantity: int
    remaining_quantity: int
    position_id: int


class ExposureTracker:
    """Tracks open positions in-memory for fast risk checks during execution."""

    def __init__(self):
        self._positions: dict[int, OpenPositionState] = {}

    def add_position(self, state: OpenPositionState) -> None:
        self._positions[state.position_id] = state
        logger.debug("Exposure added: %s %s x%d", state.instrument_root, state.side, state.quantity)

    def remove_position(self, position_id: int) -> None:
        if position_id in self._positions:
            del self._positions[position_id]

    def update_remaining(self, position_id: int, remaining: int) -> None:
        if position_id in self._positions:
            self._positions[position_id].remaining_quantity = remaining
            if remaining <= 0:
                self.remove_position(position_id)

    @property
    def total_open(self) -> int:
        return len(self._positions)

    def count_by_instrument(self, instrument_root: str) -> int:
        return sum(1 for p in self._positions.values() if p.instrument_root == instrument_root)

    def count_by_side(self, instrument_root: str, side: str) -> int:
        return sum(
            1 for p in self._positions.values()
            if p.instrument_root == instrument_root and p.side == side
        )

    @property
    def all_positions(self) -> list[OpenPositionState]:
        return list(self._positions.values())
