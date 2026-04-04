"""
Deterministic price trigger logic for futures — runs on every tick.
No AI, no async, no DB calls — must be fast.
Adapted from selfclone for futures tick-based evaluation.
"""

import logging
from collections import deque
from dataclasses import dataclass
from datetime import datetime, time
from typing import Optional

logger = logging.getLogger(__name__)

TOUCH_TOLERANCE_PCT = 0.0005


@dataclass
class Candle:
    open: float
    high: float
    low: float
    close: float
    timestamp: datetime
    volume: int = 0


@dataclass
class TriggerResult:
    triggered: bool
    setup_id: str
    trigger_level: float
    current_price: float
    condition_type: str
    reason: str


class PriceHistory:
    """Ring buffer of recent ticks for candle construction."""

    def __init__(self, max_candles: int = 20):
        self.max_candles = max_candles
        self._ticks: deque[tuple[float, datetime]] = deque(maxlen=10000)

    def add_tick(self, price: float, timestamp: datetime) -> None:
        self._ticks.append((price, timestamp))

    def get_candle(self, timeframe_min: int, periods_back: int = 0) -> Optional[Candle]:
        if not self._ticks:
            return None
        now = self._ticks[-1][1]
        total_seconds = timeframe_min * 60
        epoch = now.timestamp()
        candle_start_epoch = epoch - (epoch % total_seconds) - (periods_back * total_seconds)
        candle_end_epoch = candle_start_epoch + total_seconds

        candle_ticks = [
            (p, t) for p, t in self._ticks
            if candle_start_epoch <= t.timestamp() < candle_end_epoch
        ]
        if not candle_ticks:
            return None

        prices = [p for p, _ in candle_ticks]
        return Candle(
            open=prices[0], high=max(prices), low=min(prices), close=prices[-1],
            timestamp=datetime.fromtimestamp(candle_start_epoch), volume=len(candle_ticks),
        )

    @property
    def last_price(self) -> Optional[float]:
        return self._ticks[-1][0] if self._ticks else None


class TriggerEvaluator:
    """Evaluates trigger conditions: touch, break, reclaim, reject."""

    def evaluate(self, setup, price_history: PriceHistory, current_price: float, current_time: time) -> TriggerResult:
        setup_id = setup.id
        trigger_level = setup.trigger_level
        condition = setup.trigger_condition
        confirmation_min = setup.confirmation_timeframe_min

        if setup.filled:
            return TriggerResult(False, setup_id, trigger_level, current_price, condition, "already_filled")

        if condition == "touch":
            triggered, reason = self._eval_touch(current_price, trigger_level)
        elif condition == "break":
            triggered, reason = self._eval_break(current_price, trigger_level, price_history, confirmation_min, setup.side)
        elif condition == "reclaim":
            triggered, reason = self._eval_reclaim(current_price, trigger_level, price_history, confirmation_min, setup.side)
        elif condition == "reject":
            triggered, reason = self._eval_reject(current_price, trigger_level, price_history, confirmation_min, setup.side)
        else:
            triggered, reason = False, f"unknown_condition: {condition}"

        return TriggerResult(triggered, setup_id, trigger_level, current_price, condition, reason)

    def _eval_touch(self, price: float, level: float) -> tuple[bool, str]:
        tolerance = level * TOUCH_TOLERANCE_PCT
        if abs(price - level) <= tolerance:
            return True, f"touch: {price} within {tolerance:.4f} of {level}"
        return False, f"touch: {price} too far from {level}"

    def _eval_break(self, price: float, level: float, history: PriceHistory, tf: int, side: str) -> tuple[bool, str]:
        candle = history.get_candle(tf, periods_back=1)
        if not candle:
            return False, "break: no closed candle"
        if side == "long" and candle.close > level:
            return True, f"break long: {candle.close} > {level}"
        if side == "short" and candle.close < level:
            return True, f"break short: {candle.close} < {level}"
        return False, f"break: {candle.close} did not exceed {level}"

    def _eval_reclaim(self, price: float, level: float, history: PriceHistory, tf: int, side: str) -> tuple[bool, str]:
        prev = history.get_candle(tf, periods_back=1)
        curr = history.get_candle(tf, periods_back=0)
        if not prev or not curr:
            return False, "reclaim: insufficient data"
        if side == "long" and prev.close < level and curr.close > level:
            return True, f"reclaim long: {prev.close} < {level}, now {curr.close} >"
        if side == "short" and prev.close > level and curr.close < level:
            return True, f"reclaim short: {prev.close} > {level}, now {curr.close} <"
        return False, "reclaim: not met"

    def _eval_reject(self, price: float, level: float, history: PriceHistory, tf: int, side: str) -> tuple[bool, str]:
        candle = history.get_candle(tf, periods_back=0)
        if not candle:
            return False, "reject: no candle"
        if side == "long" and candle.high >= level and candle.close < level:
            return True, f"reject long: wick {candle.high} >= {level}, close {candle.close} below"
        if side == "short" and candle.low <= level and candle.close > level:
            return True, f"reject short: wick {candle.low} <= {level}, close {candle.close} above"
        return False, "reject: not met"
