"""
Domain data models for TradeOS Futures — lightweight dataclasses.
These map to DB tables but are not ORM models.
Futures-native: tick economics, bracket orders, contract lifecycle.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from typing import Optional

from engine.domain.enums import (
    BotPhase,
    BracketState,
    DecisionType,
    ExitReason,
    OrderIntent,
    OrderStatus,
    PlanStatus,
    ProcessGrade,
    Side,
)


@dataclass
class DailySession:
    id: int
    session_date: date
    phase: str
    market_type: str = "full_day"
    plan_id: Optional[int] = None
    session_pnl: Decimal = Decimal("0.00")
    session_pnl_ticks: int = 0
    win_count: int = 0
    loss_count: int = 0
    skip_count: int = 0
    halted: bool = False
    halt_reason: Optional[str] = None
    regime_tag: Optional[str] = None
    trade_mode: Optional[str] = None
    notes: Optional[str] = None
    created_at: Optional[datetime] = None
    closed_at: Optional[datetime] = None


@dataclass
class Plan:
    id: int
    session_date: date
    version: int
    status: str
    generated_by: str
    plan_json: dict
    feedback: Optional[str] = None
    created_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    rejected_at: Optional[datetime] = None


@dataclass
class TradeDecision:
    id: int
    session_id: int
    setup_id: str
    decision_type: str
    instrument_root: Optional[str] = None
    contract_symbol: Optional[str] = None
    side: Optional[str] = None
    trigger_price: Optional[Decimal] = None
    trigger_condition: Optional[str] = None
    risk_check_result: Optional[dict] = None
    sizing: Optional[dict] = None
    rationale: Optional[str] = None
    market_state_snapshot_id: Optional[int] = None
    playbook_id: Optional[int] = None
    skip_reason: Optional[str] = None
    created_at: Optional[datetime] = None


@dataclass
class FuturesOrder:
    id: int
    session_id: int
    decision_id: int
    client_order_id: str
    instrument_root: str
    contract_symbol: str
    side: str
    qty: int
    order_intent: str = "market"
    broker_order_id: Optional[str] = None
    status: str = "pending_submit"
    filled_price: Optional[Decimal] = None
    filled_qty: Optional[int] = None
    filled_at: Optional[datetime] = None
    reject_reason: Optional[str] = None
    attempt_number: int = 1
    parent_order_id: Optional[int] = None
    bracket_group_id: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


@dataclass
class FuturesPosition:
    id: int
    session_id: int
    instrument_root: str
    contract_symbol: str
    side: str
    quantity: int
    remaining_quantity: int
    avg_entry_price: Optional[Decimal] = None
    avg_exit_price: Optional[Decimal] = None
    entry_order_id: Optional[int] = None
    exit_order_id: Optional[int] = None
    entry_time: Optional[datetime] = None
    exit_time: Optional[datetime] = None
    exit_reason: Optional[str] = None
    realized_pnl: Optional[Decimal] = None
    realized_pnl_ticks: Optional[int] = None
    unrealized_pnl: Optional[Decimal] = None
    commission_estimate: Optional[Decimal] = None
    commission_actual: Optional[Decimal] = None
    initial_stop_ticks: Optional[int] = None
    initial_target_ticks: Optional[int] = None
    bracket_group_id: Optional[str] = None
    playbook_id: Optional[int] = None
    experiment_id: Optional[int] = None
    session_tag: Optional[str] = None
    process_grade: Optional[str] = None
    trade_review: Optional[str] = None
    exit_config: Optional[dict] = None
    created_at: Optional[datetime] = None


@dataclass
class InstrumentSpec:
    symbol_root: str
    display_name: str
    exchange: str
    product_group: str
    contract_size: int
    point_value: Decimal
    tick_size: Decimal
    tick_value: Decimal
    currency: str = "USD"
    rth_open: Optional[time] = None
    rth_close: Optional[time] = None
    globex_open: Optional[time] = None
    globex_close: Optional[time] = None
    maintenance_break_start: Optional[time] = None
    maintenance_break_end: Optional[time] = None
    expiry_cycle: str = "quarterly"
    rollover_convention: str = "volume_crossover"
    price_precision: int = 2
    min_order_size: int = 1
    max_size_student: int = 2
    max_size_apprentice: int = 5
    max_size_autonomous: int = 10


@dataclass
class ContractLifecycleEvent:
    id: int
    instrument_root: str
    front_contract: str
    next_contract: str
    rollover_date: Optional[date] = None
    event_type: str = "rollover"
    created_at: Optional[datetime] = None


@dataclass
class MarketStateSnapshot:
    id: int
    session_id: int
    snapshot_time: datetime
    regime: str
    volatility_state: Optional[str] = None
    breadth_state: Optional[str] = None
    event_state: Optional[str] = None
    trend_state: Optional[str] = None
    confidence: Optional[Decimal] = None
    trade_mode: str = "full"
    features_json: Optional[dict] = None
    reason_codes: Optional[list] = None
    created_at: Optional[datetime] = None


@dataclass
class Playbook:
    id: int
    playbook_code: str
    name: str
    status: str = "active"
    description: Optional[str] = None
    allowed_instruments: Optional[list] = None
    valid_regimes: Optional[list] = None
    invalid_regimes: Optional[list] = None
    valid_session_windows: Optional[list] = None
    invalid_event_windows: Optional[list] = None
    default_stop_model: Optional[dict] = None
    default_target_model: Optional[dict] = None
    default_partial_logic: Optional[dict] = None
    expected_hold_time: Optional[str] = None
    expected_mae_ticks: Optional[int] = None
    expected_mfe_ticks: Optional[int] = None
    max_daily_attempts: int = 3
    min_sample_for_promotion: int = 30
    created_at: Optional[datetime] = None


@dataclass
class RiskBudget:
    id: int
    session_id: int
    session_budget_total: Decimal
    session_budget_remaining: Decimal
    budget_mode: str = "normal"
    max_loss_per_trade: Optional[Decimal] = None
    computed_at: Optional[datetime] = None


@dataclass
class ExecutionQuality:
    id: int
    session_id: int
    decision_id: int
    order_id: int
    instrument_root: str
    contract_symbol: str
    spread_at_decision: Optional[Decimal] = None
    spread_at_fill: Optional[Decimal] = None
    mid_at_decision: Optional[Decimal] = None
    fill_price: Optional[Decimal] = None
    slippage_ticks: Optional[int] = None
    fill_latency_ms: Optional[int] = None
    adverse_excursion_30s_ticks: Optional[int] = None
    quality_grade: Optional[str] = None
    created_at: Optional[datetime] = None


@dataclass
class AnomalyEvent:
    id: int
    session_id: Optional[int] = None
    anomaly_type: str = ""
    severity: str = "info"
    component: Optional[str] = None
    details: Optional[dict] = None
    resolved: bool = False
    created_at: Optional[datetime] = None


@dataclass
class PhaseReadinessScore:
    id: int
    session_id: int
    phase_candidate: str
    plan_accuracy_score: Optional[Decimal] = None
    execution_reliability_score: Optional[Decimal] = None
    risk_discipline_score: Optional[Decimal] = None
    slippage_score: Optional[Decimal] = None
    system_health_score: Optional[Decimal] = None
    overall_score: Optional[Decimal] = None
    computed_at: Optional[datetime] = None


@dataclass
class Experiment:
    id: int
    experiment_code: str
    title: str
    hypothesis: Optional[str] = None
    target_metric: Optional[str] = None
    linked_playbook_id: Optional[int] = None
    baseline_definition: Optional[str] = None
    success_criteria: Optional[str] = None
    stop_criteria: Optional[str] = None
    status: str = "proposed"
    created_at: Optional[datetime] = None


@dataclass
class Rule:
    id: int
    rule_text: str
    status: str
    source: str
    debate_item_id: Optional[int] = None
    evidence: Optional[dict] = None
    sessions_active: int = 0
    win_rate: Optional[Decimal] = None
    created_at: Optional[datetime] = None
    promoted_at: Optional[datetime] = None
    rejected_at: Optional[datetime] = None


@dataclass
class DebateItem:
    id: int
    session_date: date
    proposal: str
    supporting_evidence: Optional[str] = None
    bot_confidence: str = "medium"
    priority_score: Optional[Decimal] = None
    source: str = "bot_retrospection"
    status: str = "open"
    trader_response: Optional[str] = None
    trader_notes: Optional[str] = None
    bot_rebuttal: Optional[str] = None
    rule_id: Optional[int] = None
    reopen_eligible_after_session: Optional[int] = None
    resolved_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


@dataclass
class PatternSession:
    id: int
    session_date: date
    regime_tag: Optional[str] = None
    recency_weight: Decimal = Decimal("1.0")
    regime_weight: Decimal = Decimal("1.0")
    embedding_text: Optional[str] = None
    outcomes_json: Optional[dict] = None
    lessons: Optional[str] = None
    plan_accuracy_score: Optional[Decimal] = None
    session_pnl: Optional[Decimal] = None
    session_pnl_pct: Optional[Decimal] = None
    created_at: Optional[datetime] = None


@dataclass
class OperatorAction:
    id: int
    action_type: str
    target_type: str
    target_id: Optional[int] = None
    details: Optional[dict] = None
    operator: str = "trader"
    created_at: Optional[datetime] = None
