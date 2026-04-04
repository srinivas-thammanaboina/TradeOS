"""
Deterministic market state classifier — rules-based, no ML in v1.
Converts feature snapshots into regime + trade_mode decisions.
"""

import logging
from typing import Optional

from engine.market_state.contracts import MarketStateDecision, MarketStateFeatures

logger = logging.getLogger(__name__)


class MarketStateClassifier:
    """
    Rules-based classifier. Same inputs always produce same classification.
    Version 1: deterministic rules only.
    """

    def classify(self, features: MarketStateFeatures) -> MarketStateDecision:
        """Classify market state from features."""
        reasons = []

        # Priority 1: Data quality / system health -> NO_TRADE
        if features.spread_quality_flag == "unstable":
            reasons.append("spread_unstable")
            return MarketStateDecision(
                regime="no_trade", confidence=0.9, trade_mode="blocked",
                reason_codes=reasons, features=features,
            )

        if features.latency_quality_flag == "critical":
            reasons.append("latency_critical")
            return MarketStateDecision(
                regime="no_trade", confidence=0.9, trade_mode="blocked",
                reason_codes=reasons, features=features,
            )

        # Priority 2: Event day
        if features.event_window_active:
            reasons.append(f"event_active:{features.event_type}")
            return MarketStateDecision(
                regime="event_day", confidence=0.8, trade_mode="defensive",
                reason_codes=reasons, features=features,
            )

        # Priority 3: Trend detection
        if features.intraday_trend_slope in ("up", "down"):
            if features.spread_quality_flag == "healthy":
                reasons.append(f"trending_{features.intraday_trend_slope}")
                return MarketStateDecision(
                    regime="trending", confidence=0.7, trade_mode="full",
                    reason_codes=reasons, features=features,
                )

        # Priority 4: Range detection
        if features.intraday_trend_slope == "flat":
            reasons.append("range_flat_slope")
            return MarketStateDecision(
                regime="range", confidence=0.6, trade_mode="reduced",
                reason_codes=reasons, features=features,
            )

        # Priority 5: Volatility buckets
        if features.realized_vol_bucket == "extreme":
            reasons.append("extreme_volatility")
            return MarketStateDecision(
                regime="high_vol", confidence=0.7, trade_mode="defensive",
                reason_codes=reasons, features=features,
            )

        if features.realized_vol_bucket == "low":
            reasons.append("low_volatility")
            return MarketStateDecision(
                regime="low_vol", confidence=0.5, trade_mode="reduced",
                reason_codes=reasons, features=features,
            )

        # Default: transitional
        reasons.append("insufficient_signal")
        return MarketStateDecision(
            regime="transitional", confidence=0.3, trade_mode="reduced",
            reason_codes=reasons, features=features,
        )
