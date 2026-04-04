"""
Pydantic v2 schemas for TradeOS Futures plan structure.
Futures-native: tick-based stops/targets, instrument roots, session tags.
"""

from datetime import date, time
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TriggerSchema(BaseModel):
    model_config = ConfigDict(strict=True)

    level: float
    condition: str  # touch | break | reclaim | reject
    confirmation_timeframe_min: int = 5


class ExitLevelSchema(BaseModel):
    model_config = ConfigDict(strict=True)

    target_pct: float = Field(..., gt=0)
    exit_pct: float = Field(..., gt=0, le=1.0)


class ExitSchema(BaseModel):
    model_config = ConfigDict(strict=True)

    stop_ticks: int = Field(..., gt=0)
    target_ticks: int = Field(..., gt=0)
    stop_price: Optional[float] = None
    target_price: Optional[float] = None
    time_stop_minutes: Optional[int] = None
    trail_after_partial: bool = False
    exit_levels: Optional[list[ExitLevelSchema]] = None


class SizingSchema(BaseModel):
    model_config = ConfigDict(strict=True)

    base_qty: int = Field(..., ge=1)
    sizing_modifier: float = Field(default=1.0, ge=0.1, le=1.0)


class TradeSetupSchema(BaseModel):
    model_config = ConfigDict(strict=True)

    id: str  # Format: {INSTRUMENT}-SETUP-{N}
    instrument_root: str  # MES, MNQ, ES, NQ
    playbook_code: Optional[str] = None
    priority: int = Field(..., ge=1)
    side: str  # long | short
    trigger: TriggerSchema
    confirmation: Optional[str] = None
    exit: ExitSchema
    sizing: SizingSchema
    notes: Optional[str] = None


class KeyLevelsSchema(BaseModel):
    model_config = ConfigDict(strict=True)

    prior_settle: Optional[float] = None
    prior_high: Optional[float] = None
    prior_low: Optional[float] = None
    overnight_high: Optional[float] = None
    overnight_low: Optional[float] = None
    vwap: Optional[float] = None
    value_area_high: Optional[float] = None
    value_area_low: Optional[float] = None
    poc: Optional[float] = None
    additional: Optional[dict[str, float]] = None


class BiasSchema(BaseModel):
    model_config = ConfigDict(strict=True)

    direction: str  # bullish | bearish | neutral
    conviction: str  # high | medium | low
    rationale: str


class ScenarioSchema(BaseModel):
    model_config = ConfigDict(strict=True)

    name: str
    trigger: str
    action: str
    probability: Optional[float] = None


class RiskParametersSchema(BaseModel):
    model_config = ConfigDict(strict=True)

    max_daily_loss: float = Field(..., gt=0)
    max_concurrent_positions: int = Field(default=3, ge=1)
    max_loss_per_trade: Optional[float] = None


class MarketContextSchema(BaseModel):
    model_config = ConfigDict(strict=True)

    regime: Optional[str] = None
    overnight_range: Optional[str] = None
    gap_direction: Optional[str] = None
    gap_ticks: Optional[int] = None
    economic_events: Optional[list[str]] = None
    session_type: Optional[str] = None  # RTH | Globex


class PremarketPlanSchema(BaseModel):
    model_config = ConfigDict(strict=True)

    plan_date: date
    generated_by: str  # "trader" | "bot"

    @field_validator("plan_date", mode="before")
    @classmethod
    def coerce_plan_date(cls, v):
        if isinstance(v, str):
            return date.fromisoformat(v)
        return v

    version: int = 1
    status: str = "draft"
    market_context: MarketContextSchema
    bias: BiasSchema
    key_levels: KeyLevelsSchema
    scenarios: list[ScenarioSchema] = Field(default_factory=list)
    trade_setups: list[TradeSetupSchema] = Field(..., min_length=1)
    risk_parameters: RiskParametersSchema
    rules_for_today: Optional[list[str]] = None
    warnings: Optional[list[str]] = None
