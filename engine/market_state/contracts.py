"""
Market state feature contract — defines the schema for market state classification.
All features must be deterministic and versioned.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class MarketStateFeatures:
    """Normalized feature set for market state classification."""
    # Overnight / gap features
    overnight_range_ticks: Optional[int] = None
    overnight_inventory_direction: Optional[str] = None  # "long" | "short" | "neutral"
    gap_vs_prior_settle_ticks: Optional[int] = None

    # Opening features
    opening_range_extension: Optional[str] = None  # "strong" | "weak" | "failed"
    first_hour_extension_quality: Optional[str] = None  # "clean" | "choppy" | "reversal"

    # Volatility / breadth
    realized_vol_bucket: Optional[str] = None  # "low" | "normal" | "high" | "extreme"
    breadth_confirmation: Optional[str] = None  # "confirming" | "diverging" | "neutral"

    # Price structure
    distance_from_prior_high_ticks: Optional[int] = None
    distance_from_prior_low_ticks: Optional[int] = None
    distance_from_overnight_high_ticks: Optional[int] = None
    distance_from_overnight_low_ticks: Optional[int] = None
    intraday_trend_slope: Optional[str] = None  # "up" | "down" | "flat" | "choppy"

    # Event and quality flags
    event_window_active: bool = False
    event_type: Optional[str] = None  # "CPI" | "FOMC" | "NFP" | "earnings" | None
    spread_quality_flag: Optional[str] = None  # "healthy" | "wide" | "unstable"
    latency_quality_flag: Optional[str] = None  # "normal" | "degraded" | "critical"
    rollover_proximity: bool = False

    # v2: session and infrastructure flags
    session_exception_flag: bool = False  # holiday, half-day, Sunday reopen
    session_exception_type: Optional[str] = None  # "holiday" | "half_day" | "sunday_reopen"
    broker_maintenance_proximity: bool = False

    # Metadata
    feature_version: str = "2.0"
    computed_at: Optional[datetime] = None


@dataclass
class MarketStateDecision:
    """Output of the market state classifier."""
    regime: str  # trending | range | event_day | low_vol | high_vol | transitional | no_trade
    confidence: float = 0.0  # 0.0 - 1.0
    trade_mode: str = "full"  # full | reduced | defensive | blocked
    reason_codes: list[str] = field(default_factory=list)
    features: Optional[MarketStateFeatures] = None
