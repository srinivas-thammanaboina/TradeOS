"""
TradeOS configuration — loads all env vars.
Futures-native: includes session times, instrument defaults, tick economics.
Raises ValueError on startup if any required var is missing.
"""

import os
import datetime
from dataclasses import dataclass, field

import pytz


def _require(var: str) -> str:
    """Get required env var or raise ValueError."""
    value = os.environ.get(var)
    if value is None or value.strip() == "":
        raise ValueError(f"Required environment variable {var} is not set")
    return value


def _require_int(var: str) -> int:
    return int(_require(var))


def _require_float(var: str) -> float:
    return float(_require(var))


def _require_time(var: str) -> datetime.time:
    """Parse HH:MM string to datetime.time."""
    raw = _require(var)
    parts = raw.split(":")
    if len(parts) != 2:
        raise ValueError(f"{var} must be in HH:MM format, got: {raw}")
    return datetime.time(int(parts[0]), int(parts[1]))


def _optional(var: str, default: str = "") -> str:
    return os.environ.get(var, default)


def _optional_int(var: str, default: int = 0) -> int:
    val = os.environ.get(var)
    return int(val) if val else default


def _optional_float(var: str, default: float = 0.0) -> float:
    val = os.environ.get(var)
    return float(val) if val else default


@dataclass(frozen=True)
class Settings:
    # Product
    PRODUCT_NAME: str
    TRADING_DOMAIN: str  # "futures" | "stocks_options"

    # Broker — IBKR first for v1 futures, adapter-based for future evaluation
    BROKER_ADAPTER: str  # "ibkr" for v1
    BROKER_PAPER_MODE: bool
    BROKER_ACK_TIMEOUT_MS: int  # stale_ack threshold
    BROKER_RECONCILE_TIMEOUT_MS: int  # escalation to unknown_needs_reconcile

    # IBKR-specific connection (used when BROKER_ADAPTER=ibkr)
    IBKR_HOST: str
    IBKR_PORT: int
    IBKR_CLIENT_ID: int

    # Anthropic (optional — only needed for post-session AI features)
    ANTHROPIC_API_KEY: str
    CLAUDE_MODEL: str

    # Postgres
    POSTGRES_HOST: str
    POSTGRES_PORT: int
    POSTGRES_DB: str
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str

    # Redis
    REDIS_HOST: str
    REDIS_PORT: int

    # Auth
    JWT_SECRET: str
    JWT_EXPIRY_HOURS: int
    TRADER_EMAIL: str
    TRADER_PASSWORD_HASH: str

    # Bot core
    BOT_PHASE: str
    TIMEZONE: str
    MAX_DAILY_LOSS: float
    MAX_SESSION_LOSS: float
    MAX_CONSECUTIVE_LOSSES: int
    MAX_CONCURRENT_POSITIONS: int
    MAX_POSITIONS_PER_INSTRUMENT: int
    MAX_DAILY_TRADES: int

    # Futures-specific
    PRIMARY_INSTRUMENT: str  # v1: single primary instrument for state/execution ("MES")
    SECONDARY_INSTRUMENTS: str  # observation only in v1 ("MNQ")
    RTH_START: datetime.time
    RTH_END: datetime.time
    FLAT_BY_EOD: bool
    EVENT_BLACKOUT_ENABLED: bool

    # Session schedule
    PLAN_APPROVAL_DEADLINE: datetime.time
    EOD_REVIEW_TIME: datetime.time
    WEEKLY_REVIEW_DAY: str
    WEEKLY_REVIEW_TIME: datetime.time
    AI_BLACKOUT_START: datetime.time
    AI_BLACKOUT_END: datetime.time

    # Analytics
    PLAN_ACCURACY_TARGET: float
    RETRIEVED_MEMORY_TOP_N: int

    # Reliability
    DASHBOARD_ACK_RETRIES: int
    DASHBOARD_ACK_INTERVAL_SECONDS: int
    ORDER_MAX_RETRY_ATTEMPTS: int

    # Debate
    DEBATE_MAX_OPEN_ITEMS: int
    DEBATE_MAX_PER_DAY: int
    DEBATE_REOPEN_COOLDOWN_SESSIONS: int

    # Storage
    DATA_PATH: str
    REPORTS_PATH: str
    SNAPSHOTS_PATH: str

    # Domain
    DOMAIN: str
    BOT_SUBDOMAIN: str

    # Derived
    tz: object = field(init=False, repr=False)

    def __post_init__(self):
        try:
            tz = pytz.timezone(self.TIMEZONE)
        except pytz.exceptions.UnknownTimeZoneError:
            raise ValueError(f"Invalid timezone: {self.TIMEZONE}")
        object.__setattr__(self, "tz", tz)

        valid_phases = {"student", "apprentice", "autonomous"}
        if self.BOT_PHASE.lower() not in valid_phases:
            raise ValueError(f"BOT_PHASE must be one of {valid_phases}, got: {self.BOT_PHASE}")

        valid_domains = {"futures", "stocks_options"}
        if self.TRADING_DOMAIN.lower() not in valid_domains:
            raise ValueError(f"TRADING_DOMAIN must be one of {valid_domains}, got: {self.TRADING_DOMAIN}")

        valid_days = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}
        if self.WEEKLY_REVIEW_DAY.lower() not in valid_days:
            raise ValueError(f"WEEKLY_REVIEW_DAY must be a day name, got: {self.WEEKLY_REVIEW_DAY}")


def load_settings() -> Settings:
    """Load all settings from environment variables."""
    return Settings(
        PRODUCT_NAME=_optional("PRODUCT_NAME", "TradeOS"),
        TRADING_DOMAIN=_optional("TRADING_DOMAIN", "futures"),
        BROKER_ADAPTER=_optional("BROKER_ADAPTER", "ibkr"),
        BROKER_PAPER_MODE=os.environ.get("BROKER_PAPER_MODE", "true").lower() in ("true", "1", "yes"),
        BROKER_ACK_TIMEOUT_MS=_optional_int("BROKER_ACK_TIMEOUT_MS", 5000),
        BROKER_RECONCILE_TIMEOUT_MS=_optional_int("BROKER_RECONCILE_TIMEOUT_MS", 15000),
        IBKR_HOST=_optional("IBKR_HOST", "127.0.0.1"),
        IBKR_PORT=_optional_int("IBKR_PORT", 4002),
        IBKR_CLIENT_ID=_optional_int("IBKR_CLIENT_ID", 1),
        ANTHROPIC_API_KEY=_optional("ANTHROPIC_API_KEY", ""),
        CLAUDE_MODEL=_optional("CLAUDE_MODEL", "claude-opus-4-5-20250414"),
        POSTGRES_HOST=_require("POSTGRES_HOST"),
        POSTGRES_PORT=_require_int("POSTGRES_PORT"),
        POSTGRES_DB=_require("POSTGRES_DB"),
        POSTGRES_USER=_require("POSTGRES_USER"),
        POSTGRES_PASSWORD=_require("POSTGRES_PASSWORD"),
        REDIS_HOST=_require("REDIS_HOST"),
        REDIS_PORT=_require_int("REDIS_PORT"),
        JWT_SECRET=_require("JWT_SECRET"),
        JWT_EXPIRY_HOURS=_require_int("JWT_EXPIRY_HOURS"),
        TRADER_EMAIL=_require("TRADER_EMAIL"),
        TRADER_PASSWORD_HASH=_require("TRADER_PASSWORD_HASH"),
        BOT_PHASE=_require("BOT_PHASE"),
        TIMEZONE=_require("TIMEZONE"),
        MAX_DAILY_LOSS=_require_float("MAX_DAILY_LOSS"),
        MAX_SESSION_LOSS=_optional_float("MAX_SESSION_LOSS", 500.0),
        MAX_CONSECUTIVE_LOSSES=_optional_int("MAX_CONSECUTIVE_LOSSES", 3),
        MAX_CONCURRENT_POSITIONS=_optional_int("MAX_CONCURRENT_POSITIONS", 3),
        MAX_POSITIONS_PER_INSTRUMENT=_optional_int("MAX_POSITIONS_PER_INSTRUMENT", 1),
        MAX_DAILY_TRADES=_optional_int("MAX_DAILY_TRADES", 10),
        PRIMARY_INSTRUMENT=_optional("PRIMARY_INSTRUMENT", "MES"),
        SECONDARY_INSTRUMENTS=_optional("SECONDARY_INSTRUMENTS", "MNQ"),
        RTH_START=_require_time("RTH_START"),
        RTH_END=_require_time("RTH_END"),
        FLAT_BY_EOD=os.environ.get("FLAT_BY_EOD", "true").lower() in ("true", "1", "yes"),
        EVENT_BLACKOUT_ENABLED=os.environ.get("EVENT_BLACKOUT_ENABLED", "true").lower() in ("true", "1", "yes"),
        PLAN_APPROVAL_DEADLINE=_require_time("PLAN_APPROVAL_DEADLINE"),
        EOD_REVIEW_TIME=_require_time("EOD_REVIEW_TIME"),
        WEEKLY_REVIEW_DAY=_require("WEEKLY_REVIEW_DAY"),
        WEEKLY_REVIEW_TIME=_require_time("WEEKLY_REVIEW_TIME"),
        AI_BLACKOUT_START=_require_time("AI_BLACKOUT_START"),
        AI_BLACKOUT_END=_require_time("AI_BLACKOUT_END"),
        PLAN_ACCURACY_TARGET=_optional_float("PLAN_ACCURACY_TARGET", 0.70),
        RETRIEVED_MEMORY_TOP_N=_optional_int("RETRIEVED_MEMORY_TOP_N", 10),
        DASHBOARD_ACK_RETRIES=_optional_int("DASHBOARD_ACK_RETRIES", 3),
        DASHBOARD_ACK_INTERVAL_SECONDS=_optional_int("DASHBOARD_ACK_INTERVAL_SECONDS", 2),
        ORDER_MAX_RETRY_ATTEMPTS=_optional_int("ORDER_MAX_RETRY_ATTEMPTS", 3),
        DEBATE_MAX_OPEN_ITEMS=_optional_int("DEBATE_MAX_OPEN_ITEMS", 3),
        DEBATE_MAX_PER_DAY=_optional_int("DEBATE_MAX_PER_DAY", 5),
        DEBATE_REOPEN_COOLDOWN_SESSIONS=_optional_int("DEBATE_REOPEN_COOLDOWN_SESSIONS", 20),
        DATA_PATH=_optional("DATA_PATH", "/data"),
        REPORTS_PATH=_optional("REPORTS_PATH", "/data/reports"),
        SNAPSHOTS_PATH=_optional("SNAPSHOTS_PATH", "/data/snapshots"),
        DOMAIN=_optional("DOMAIN", "localhost"),
        BOT_SUBDOMAIN=_optional("BOT_SUBDOMAIN", "bot.localhost"),
    )
