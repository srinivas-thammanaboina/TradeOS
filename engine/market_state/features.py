"""
Market state feature extraction — deterministic, no AI.
Computes normalized features from market data for classification.
"""

import logging
from datetime import datetime
from typing import Optional

from engine.market_state.contracts import MarketStateFeatures

logger = logging.getLogger(__name__)


class FeatureExtractor:
    """Extracts market state features from raw market data."""

    def __init__(self, instrument_registry):
        self.registry = instrument_registry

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
        event_calendar: Optional[list[dict]] = None,
    ) -> MarketStateFeatures:
        """Extract features from available market data."""
        spec = self.registry.get(symbol_root)
        tick_size = float(spec.tick_size) if spec else 0.25

        features = MarketStateFeatures(computed_at=datetime.utcnow())

        # Gap vs prior settle
        if prior_settle and current_price:
            gap_points = current_price - prior_settle
            features.gap_vs_prior_settle_ticks = int(gap_points / tick_size) if tick_size > 0 else 0

        # Overnight range
        if overnight_high and overnight_low:
            range_points = overnight_high - overnight_low
            features.overnight_range_ticks = int(range_points / tick_size) if tick_size > 0 else 0

        # Distance from key levels
        if prior_high and current_price:
            features.distance_from_prior_high_ticks = int((current_price - prior_high) / tick_size)
        if prior_low and current_price:
            features.distance_from_prior_low_ticks = int((current_price - prior_low) / tick_size)
        if overnight_high and current_price:
            features.distance_from_overnight_high_ticks = int((current_price - overnight_high) / tick_size)
        if overnight_low and current_price:
            features.distance_from_overnight_low_ticks = int((current_price - overnight_low) / tick_size)

        # Spread quality
        if current_spread is not None:
            if current_spread <= tick_size * 1.5:
                features.spread_quality_flag = "healthy"
            elif current_spread <= tick_size * 3:
                features.spread_quality_flag = "wide"
            else:
                features.spread_quality_flag = "unstable"

        # Event flags
        if event_calendar:
            for event in event_calendar:
                if event.get("active", False):
                    features.event_window_active = True
                    features.event_type = event.get("type")
                    break

        return features
