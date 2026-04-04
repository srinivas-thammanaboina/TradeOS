"""
Market state feature extraction — deterministic, no AI.
Computes ALL features needed by the classifier from market data.
Every classifier branch must be backed by a real extracted feature.
"""

import logging
import math
from collections import deque
from datetime import datetime
from typing import Optional

from engine.market_state.contracts import MarketStateFeatures

logger = logging.getLogger(__name__)


class FeatureExtractor:
    """
    Extracts market state features from raw market data.
    Maintains a rolling price buffer for trend slope and volatility calculation.
    """

    def __init__(self, instrument_registry):
        self.registry = instrument_registry
        # Rolling price buffer per instrument for trend/vol calculations
        self._price_buffer: dict[str, deque] = {}  # root -> deque of (price, timestamp)
        self._buffer_size = 60  # ~60 ticks for slope/vol estimation

    def record_tick(self, symbol_root: str, price: float, timestamp: Optional[datetime] = None) -> None:
        """Record a price tick for trend slope and volatility calculations."""
        if symbol_root not in self._price_buffer:
            self._price_buffer[symbol_root] = deque(maxlen=self._buffer_size)
        self._price_buffer[symbol_root].append((price, timestamp or datetime.utcnow()))

    def extract(
        self,
        symbol_root: str,
        current_price: float,
        prior_settle: Optional[float] = None,
        prior_high: Optional[float] = None,
        prior_low: Optional[float] = None,
        overnight_high: Optional[float] = None,
        overnight_low: Optional[float] = None,
        current_spread: Optional[float] = None,
        quote_age_ms: Optional[int] = None,
        event_calendar: Optional[list[dict]] = None,
    ) -> MarketStateFeatures:
        """Extract ALL features needed by the classifier."""
        spec = self.registry.get(symbol_root)
        tick_size = float(spec.tick_size) if spec else 0.25

        features = MarketStateFeatures(computed_at=datetime.utcnow())

        # ── Gap / Overnight ─────────────────────────────────────
        if prior_settle and current_price:
            gap_points = current_price - prior_settle
            features.gap_vs_prior_settle_ticks = int(gap_points / tick_size) if tick_size > 0 else 0

        if overnight_high and overnight_low:
            range_points = overnight_high - overnight_low
            features.overnight_range_ticks = int(range_points / tick_size) if tick_size > 0 else 0

            # Overnight inventory direction
            if prior_settle:
                overnight_mid = (overnight_high + overnight_low) / 2
                if current_price > overnight_mid + tick_size * 4:
                    features.overnight_inventory_direction = "long"
                elif current_price < overnight_mid - tick_size * 4:
                    features.overnight_inventory_direction = "short"
                else:
                    features.overnight_inventory_direction = "neutral"

        # ── Distance from Key Levels ────────────────────────────
        if prior_high and current_price:
            features.distance_from_prior_high_ticks = int((current_price - prior_high) / tick_size)
        if prior_low and current_price:
            features.distance_from_prior_low_ticks = int((current_price - prior_low) / tick_size)
        if overnight_high and current_price:
            features.distance_from_overnight_high_ticks = int((current_price - overnight_high) / tick_size)
        if overnight_low and current_price:
            features.distance_from_overnight_low_ticks = int((current_price - overnight_low) / tick_size)

        # ── Intraday Trend Slope ────────────────────────────────
        # Computed from rolling price buffer using simple linear regression proxy
        features.intraday_trend_slope = self._compute_trend_slope(symbol_root, tick_size)

        # ── Realized Volatility Bucket ──────────────────────────
        # Computed from rolling price buffer standard deviation
        features.realized_vol_bucket = self._compute_vol_bucket(symbol_root, tick_size)

        # ── Spread Quality ──────────────────────────────────────
        if current_spread is not None:
            if current_spread <= tick_size * 1.5:
                features.spread_quality_flag = "healthy"
            elif current_spread <= tick_size * 3:
                features.spread_quality_flag = "wide"
            else:
                features.spread_quality_flag = "unstable"

        # ── Latency Quality ─────────────────────────────────────
        if quote_age_ms is not None:
            if quote_age_ms < 500:
                features.latency_quality_flag = "normal"
            elif quote_age_ms < 2000:
                features.latency_quality_flag = "degraded"
            else:
                features.latency_quality_flag = "critical"
        else:
            features.latency_quality_flag = "normal"  # Default safe when not measured

        # ── Event Flags ─────────────────────────────────────────
        if event_calendar:
            for event in event_calendar:
                if event.get("active", False):
                    features.event_window_active = True
                    features.event_type = event.get("type")
                    break

        return features

    def _compute_trend_slope(self, symbol_root: str, tick_size: float) -> str:
        """
        Compute intraday trend slope from rolling price buffer.
        Uses price change over the buffer window, normalized to ticks.
        Returns: "up" | "down" | "flat" | "choppy"
        """
        buf = self._price_buffer.get(symbol_root)
        if not buf or len(buf) < 10:
            return "flat"  # Insufficient data

        prices = [p for p, _ in buf]
        first_third = sum(prices[:len(prices)//3]) / (len(prices)//3)
        last_third = sum(prices[-(len(prices)//3):]) / (len(prices)//3)

        change_ticks = (last_third - first_third) / tick_size if tick_size > 0 else 0

        # Also measure choppiness: count direction changes
        direction_changes = 0
        for i in range(2, len(prices)):
            if (prices[i] - prices[i-1]) * (prices[i-1] - prices[i-2]) < 0:
                direction_changes += 1
        chop_ratio = direction_changes / max(1, len(prices) - 2)

        if chop_ratio > 0.6:
            return "choppy"
        elif change_ticks > 4:
            return "up"
        elif change_ticks < -4:
            return "down"
        else:
            return "flat"

    def _compute_vol_bucket(self, symbol_root: str, tick_size: float) -> str:
        """
        Compute realized volatility bucket from rolling price buffer.
        Uses tick-level standard deviation of returns.
        Returns: "low" | "normal" | "high" | "extreme"
        """
        buf = self._price_buffer.get(symbol_root)
        if not buf or len(buf) < 10:
            return "normal"  # Insufficient data

        prices = [p for p, _ in buf]
        returns = [(prices[i] - prices[i-1]) / tick_size for i in range(1, len(prices))]

        if not returns:
            return "normal"

        mean_ret = sum(returns) / len(returns)
        variance = sum((r - mean_ret) ** 2 for r in returns) / len(returns)
        std_ticks = math.sqrt(variance)

        if std_ticks < 1.0:
            return "low"
        elif std_ticks < 3.0:
            return "normal"
        elif std_ticks < 6.0:
            return "high"
        else:
            return "extreme"
