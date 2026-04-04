"""
Partial exit manager for TradeOS Futures.
Tick-based partial exits using exit levels from playbook config.
Preserves at least 1 runner contract.
"""

import logging
import math
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class ExitLevelConfig:
    target_pct: float  # e.g. 0.50 = 50% of target distance
    exit_pct: float    # e.g. 0.33 = exit 33% of original position


@dataclass
class PartialExitDecision:
    should_exit: bool
    contracts_to_exit: int = 0
    contracts_remaining: int = 0
    level_index: int = 0
    reason: str = ""


class PartialsManager:
    """
    Evaluates whether a partial exit level has been hit.
    Works in ticks from entry price and target distance.
    """

    def evaluate(
        self,
        entry_price: float,
        current_price: float,
        original_qty: int,
        remaining_qty: int,
        target_distance_ticks: int,
        tick_size: float,
        exit_levels: list[ExitLevelConfig],
        levels_filled: list[int],
        side: str = "long",
    ) -> Optional[PartialExitDecision]:
        """
        Check if any unfilled exit level has been triggered.
        Returns the LOWEST unfilled level that's been hit.
        """
        if not exit_levels or remaining_qty <= 1:
            return None

        # Compute current P&L in ticks
        if side == "long":
            pnl_ticks = (current_price - entry_price) / tick_size
        else:
            pnl_ticks = (entry_price - current_price) / tick_size

        if pnl_ticks <= 0:
            return None

        # Target distance in price
        target_distance_price = target_distance_ticks * tick_size
        if target_distance_price <= 0:
            return None

        for i, level in enumerate(exit_levels):
            if i in levels_filled:
                continue

            # Level target in ticks
            level_target_ticks = target_distance_ticks * level.target_pct

            if pnl_ticks >= level_target_ticks:
                # This level is hit
                contracts_to_exit = max(1, math.floor(level.exit_pct * original_qty))

                # Preserve at least 1 runner
                new_remaining = remaining_qty - contracts_to_exit
                if new_remaining < 1:
                    contracts_to_exit = remaining_qty - 1
                    new_remaining = 1

                if contracts_to_exit <= 0:
                    continue

                return PartialExitDecision(
                    should_exit=True,
                    contracts_to_exit=contracts_to_exit,
                    contracts_remaining=new_remaining,
                    level_index=i,
                    reason=f"partial_L{i}: pnl={pnl_ticks:.1f}t >= target={level_target_ticks:.1f}t, exit {contracts_to_exit}/{remaining_qty}",
                )

        return None
