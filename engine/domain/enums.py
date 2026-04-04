"""All domain enumerations for TradeOS Futures."""

from enum import Enum


class BotPhase(str, Enum):
    STUDENT = "student"
    APPRENTICE = "apprentice"
    AUTONOMOUS = "autonomous"


class TradingDomain(str, Enum):
    FUTURES = "futures"
    STOCKS_OPTIONS = "stocks_options"


class PlanStatus(str, Enum):
    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


class DecisionType(str, Enum):
    ENTRY = "entry"
    EXIT = "exit"
    SKIP = "skip"
    HALT = "halt"


class OrderStatus(str, Enum):
    PENDING_SUBMIT = "pending_submit"
    ACKNOWLEDGED = "acknowledged"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    STALE_ACK = "stale_ack"
    UNKNOWN_NEEDS_RECONCILE = "unknown_needs_reconcile"


class OrderIntent(str, Enum):
    MARKET = "market"
    LIMIT = "limit"
    STOP_MARKET = "stop_market"
    STOP_LIMIT = "stop_limit"
    BRACKET = "bracket"
    OCO = "oco"
    FLATTEN_ALL = "flatten_all"


class Side(str, Enum):
    LONG = "long"
    SHORT = "short"


class ExitReason(str, Enum):
    TARGET = "target"
    STOP = "stop"
    TIME_STOP = "time_stop"
    PARTIAL = "partial"
    DAILY_HALT = "daily_halt"
    SESSION_HALT = "session_halt"
    FORCE_CLOSE = "force_close"
    FLATTEN_ALL = "flatten_all"
    MANUAL = "manual"
    BRACKET_STOP = "bracket_stop"
    BRACKET_TARGET = "bracket_target"
    RECONCILIATION = "reconciliation"


class SessionTag(str, Enum):
    """Default session taxonomy for index futures (ET) per v2 spec."""
    GLOBEX_OVERNIGHT = "globex_overnight"      # 6:00 PM – 9:00 AM
    PRE_OPEN = "pre_open"                      # 9:00 AM – 9:30 AM
    OPENING_DRIVE = "opening_drive"            # 9:30 AM – 10:15 AM
    MID_MORNING = "mid_morning"                # 10:15 AM – 11:30 AM
    LUNCH = "lunch"                            # 11:30 AM – 1:00 PM
    AFTERNOON = "afternoon"                    # 1:00 PM – 3:30 PM
    SETTLEMENT_CLOSE = "settlement_close"      # 3:30 PM – 4:00 PM
    POST_CLOSE_MAINTENANCE = "post_close_maintenance"  # 4:00 PM – 6:00 PM


class Regime(str, Enum):
    TRENDING = "trending"
    RANGE = "range"
    EVENT_DAY = "event_day"
    LOW_VOL = "low_vol"
    HIGH_VOL = "high_vol"
    TRANSITIONAL = "transitional"
    NO_TRADE = "no_trade"


class TradeMode(str, Enum):
    FULL = "full"
    REDUCED = "reduced"
    DEFENSIVE = "defensive"
    BLOCKED = "blocked"


class BudgetMode(str, Enum):
    NORMAL = "normal"
    REDUCED = "reduced"
    DEFENSIVE = "defensive"
    BLOCKED = "blocked"


class AllocationDecision(str, Enum):
    ALLOCATE_FULL = "allocate_full"
    ALLOCATE_HALF = "allocate_half"
    ALLOCATE_PROBE = "allocate_probe"
    SKIP = "skip"


class RolloutMode(str, Enum):
    OBSERVE_ONLY = "observe_only"
    PAPER_SHADOW = "paper_shadow"
    PAPER_ACTIVE = "paper_active"
    MICRO_LIVE = "micro_live"
    LIMITED_LIVE = "limited_live"


class PlaybookStatus(str, Enum):
    ACTIVE = "active"
    DISABLED = "disabled"
    PROBATION = "probation"
    RETIRED = "retired"


class RuleStatus(str, Enum):
    HYPOTHESIS = "hypothesis"
    PROBATION = "probation"
    CONFIRMED = "confirmed"
    HARDCODED = "hardcoded"


class DebateStatus(str, Enum):
    OPEN = "open"
    AGREED = "agreed"
    DISAGREED = "disagreed"
    NEEDS_DATA = "needs_data"
    MODIFIED = "modified"
    WITHDRAWN = "withdrawn"


class ExperimentStatus(str, Enum):
    PROPOSED = "proposed"
    OBSERVING = "observing"
    RUNNING = "running"
    PAUSED = "paused"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"


class ProcessGrade(str, Enum):
    A = "A"
    B = "B"
    C = "C"
    D = "D"


class Conviction(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ExecutionQualityGrade(str, Enum):
    EXCELLENT = "excellent"
    GOOD = "good"
    ACCEPTABLE = "acceptable"
    POOR = "poor"
    CRITICAL = "critical"


class AnomalySeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    DEGRADE = "degrade"
    HALT = "halt"


class HealthAction(str, Enum):
    ALLOW = "allow"
    REDUCE_SIZE = "reduce_size"
    BLOCK_TRADE = "block_trade"
    HALT_INSTRUMENT = "halt_instrument"
    HALT_SYSTEM = "halt_system"


class BracketState(str, Enum):
    PENDING = "pending"
    ACTIVE = "active"
    PARTIAL = "partial"
    FILLED = "filled"
    CANCELLED = "cancelled"


class ReconciliationStatus(str, Enum):
    MATCHED = "matched"
    ORPHAN_BROKER = "orphan_broker"
    ORPHAN_LOCAL = "orphan_local"
    MISMATCH = "mismatch"
    RESOLVED = "resolved"


class SkipReason(str, Enum):
    BLOCKED_BY_MARKET_STATE = "blocked_by_market_state"
    BLOCKED_BY_EVENT_WINDOW = "blocked_by_event_window"
    BLOCKED_BY_EXECUTION_QUALITY = "blocked_by_execution_quality"
    BLOCKED_BY_BOT_HEALTH = "blocked_by_bot_health"
    BLOCKED_BY_RISK_BUDGET = "blocked_by_risk_budget"
    PLAYBOOK_INVALID_FOR_STATE = "playbook_invalid_for_state"
    CONFIDENCE_TOO_LOW = "confidence_too_low"
    CONTRACT_STALE = "contract_stale"
    SPREAD_TOO_WIDE = "spread_too_wide"
    CONSECUTIVE_LOSS_GATE = "consecutive_loss_gate"
