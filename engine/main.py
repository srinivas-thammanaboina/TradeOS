"""
Main entry point — bootstraps the entire TradeOS Futures engine.
Startup: config -> DB -> Redis -> YAML rules -> instruments -> broker -> reconcile -> scheduler -> API.
"""

import asyncio
import logging
import sys
from pathlib import Path

import pytz
import redis.asyncio as aioredis
import uvicorn
import yaml

from engine.config import load_settings
from engine.storage.db import init_pool, run_migrations, close_pool
from engine.instruments.registry import InstrumentRegistry
from engine.contracts.rollover_service import RolloverService
from engine.market_state.classifier import MarketStateClassifier
from engine.market_state.features import FeatureExtractor
from engine.market_state.snapshot_writer import SnapshotWriter
from engine.market_state.service import MarketStateService
from engine.market_state.morning_data import MorningDataPull
from engine.playbooks.registry import PlaybookRegistry
from engine.playbooks.resolver import PlaybookResolver
from engine.broker.ibkr_adapter import IBKRBrokerAdapter
from engine.broker.ibkr_data import IBKRMarketDataAdapter
from engine.broker.ibkr_calendar import SessionCalendarService
from engine.risk.risk_manager import RiskManager
from engine.risk.halts import HaltManager
from engine.health.governor import BotHealthGovernor
from engine.scheduler import EngineScheduler
from engine.api.app import create_app, broadcast_ws

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("tradeos")

RULES_DIR = Path(__file__).parent / "rules"


class _NullRedis:
    """Null-safe Redis stub."""
    async def publish(self, *a, **kw): pass
    async def subscribe(self, *a, **kw): pass
    async def ping(self): return True
    async def close(self): pass
    async def get(self, *a, **kw): return None
    async def set(self, *a, **kw): pass


def _validate_yaml_rules() -> None:
    """Load and validate all YAML rule files at startup."""
    rule_files = [
        "hard_rules.yaml",
        "autonomy_rules.yaml",
        "regime_rules.yaml",
        "trigger_rules.yaml",
        "exit_templates.yaml",
        "session_windows.yaml",
    ]
    for filename in rule_files:
        path = RULES_DIR / filename
        if not path.exists():
            raise FileNotFoundError(f"Required rules file missing: {path}")
        with open(path) as f:
            data = yaml.safe_load(f)
        if data is None:
            raise ValueError(f"Rules file is empty: {path}")
        logger.info("Validated rules file: %s", filename)


async def startup() -> None:
    """
    Full startup sequence:
    1. Load config, validate env vars
    2. Connect to Postgres, run migrations
    3. Connect to Redis
    4. Load YAML rules
    5. Load instrument specs
    6. Load contract lifecycle
    7. Seed playbooks
    8. Initialize market state engine
    9. Start scheduler
    10. Start FastAPI
    """

    # Step 1: Load config
    logger.info("Step 1: Loading configuration...")
    try:
        settings = load_settings()
    except ValueError as e:
        logger.critical("Configuration error: %s", e)
        sys.exit(1)
    logger.info(
        "Configuration loaded — phase=%s, domain=%s, instruments=%s",
        settings.BOT_PHASE, settings.TRADING_DOMAIN, settings.PRIMARY_INSTRUMENT,
    )

    # Step 2: Postgres
    logger.info("Step 2: Connecting to Postgres...")
    db_pool = await init_pool()
    await run_migrations()

    # Step 3: Redis
    logger.info("Step 3: Connecting to Redis...")
    redis_is_stub = False
    redis_client = aioredis.Redis(
        host=settings.REDIS_HOST,
        port=settings.REDIS_PORT,
        decode_responses=True,
    )
    try:
        await redis_client.ping()
        logger.info("Redis connected")
    except Exception as e:
        logger.warning("Redis connection failed: %s — using null-safe stub", e)
        redis_client = _NullRedis()
        redis_is_stub = True

    # Step 4: YAML rules
    logger.info("Step 4: Validating YAML rules...")
    _validate_yaml_rules()

    # Step 5: Instrument registry
    logger.info("Step 5: Loading instrument specs...")
    instrument_registry = InstrumentRegistry()
    instrument_registry.load()

    # Step 6: Contract lifecycle
    logger.info("Step 6: Loading contract lifecycle...")
    rollover_service = RolloverService(db_pool, instrument_registry)
    await rollover_service.load_active_contracts()

    # Step 7: Playbook registry
    logger.info("Step 7: Loading playbooks...")
    playbook_registry = PlaybookRegistry(db_pool)
    await playbook_registry.seed_from_yaml()
    await playbook_registry.load()

    # Step 8: IBKR Broker Adapter
    logger.info("Step 8: Connecting to IBKR...")
    if settings.BROKER_ADAPTER != "ibkr":
        logger.error("Only IBKR broker is supported in v1. Got: %s", settings.BROKER_ADAPTER)
        sys.exit(1)

    broker_adapter = IBKRBrokerAdapter(
        host=settings.IBKR_HOST,
        port=settings.IBKR_PORT,
        client_id=settings.IBKR_CLIENT_ID,
        paper=settings.BROKER_PAPER_MODE,
        ack_timeout_ms=settings.BROKER_ACK_TIMEOUT_MS,
        reconcile_timeout_ms=settings.BROKER_RECONCILE_TIMEOUT_MS,
    )
    broker_connected = False
    try:
        broker_connected = await broker_adapter.connect()
        if broker_connected:
            logger.info("IBKR connected — paper=%s", settings.BROKER_PAPER_MODE)
        else:
            logger.warning("IBKR connection failed — engine will start without broker")
    except Exception as e:
        logger.warning("IBKR connection error: %s — continuing without broker", e)

    # Market data adapter (shares the IB connection)
    market_data = IBKRMarketDataAdapter(broker_adapter.ib) if broker_connected else None

    # Session calendar service
    session_calendar = SessionCalendarService(
        ib_adapter=broker_adapter if broker_connected else None,
        timezone_str=settings.TIMEZONE,
    )
    session_calendar.load_config()

    # Step 9: Market state engine
    logger.info("Step 9: Initializing market state engine...")
    feature_extractor = FeatureExtractor(instrument_registry)
    classifier = MarketStateClassifier()
    snapshot_writer = SnapshotWriter(db_pool)
    playbook_resolver = PlaybookResolver(
        playbook_registry,
        session_calendar=session_calendar,
        db_pool=db_pool,
    )

    # MarketStateService — orchestrates the full pipeline
    market_state_service = MarketStateService(
        feature_extractor=feature_extractor,
        classifier=classifier,
        snapshot_writer=snapshot_writer,
        session_calendar=session_calendar,
        instrument_registry=instrument_registry,
        db_pool=db_pool,
        timezone_str=settings.TIMEZONE,
        cadence_seconds=300,  # 5 minutes
    )

    # Morning data pull service
    morning_data_pull = MorningDataPull(
        market_data_adapter=market_data,
        instrument_registry=instrument_registry,
        session_calendar=session_calendar,
        timezone_str=settings.TIMEZONE,
    )

    # Risk manager and health governor
    risk_manager = RiskManager(settings, instrument_registry)
    halt_manager = HaltManager(db_pool)
    health_governor = BotHealthGovernor(db_pool)

    # Step 10: Scheduler (now wired to market state)
    logger.info("Step 10: Starting scheduler...")

    async def _broadcast_ws(event: dict) -> None:
        """Broadcast event to WebSocket clients (wired after app creation)."""
        if hasattr(app, "state") and hasattr(app.state, "ws_clients"):
            await broadcast_ws(app, event)

    scheduler = EngineScheduler(
        settings=settings,
        db_pool=db_pool,
        market_state_service=market_state_service,
        morning_data_pull=morning_data_pull,
        session_calendar=session_calendar,
        broadcast_fn=_broadcast_ws,
    )
    scheduler.setup_jobs()
    scheduler.start()

    # Step 11: FastAPI
    logger.info("Step 11: Starting FastAPI app...")
    app = create_app(settings, db_pool, redis_client)

    # Wire market state change events to WebSocket broadcast
    async def _on_state_change(data: dict) -> None:
        await broadcast_ws(app, data)
    market_state_service.on_state_change(_on_state_change)
    market_state_service.on_snapshot(lambda data: asyncio.create_task(broadcast_ws(app, {**data, "event": "market_state_snapshot"})))

    # Wire live market data into MarketStateService
    if market_data and broker_connected:
        primary_instrument = settings.PRIMARY_INSTRUMENT
        active_contract = rollover_service.get_active_contract(primary_instrument)
        if active_contract:
            def _on_quote_for_state(quote: dict) -> None:
                """Forward live quotes into market state service."""
                market_state_service.update_live_data(primary_instrument, quote)
            await market_data.subscribe_quotes([active_contract], _on_quote_for_state)
            logger.info("Live data wired to MarketStateService: %s (%s)", primary_instrument, active_contract)
        else:
            logger.warning("No active contract for %s — market state will run without live data until morning pull", primary_instrument)

    # Store all engine references on app state
    app.state.instrument_registry = instrument_registry
    app.state.rollover_service = rollover_service
    app.state.playbook_registry = playbook_registry
    app.state.playbook_resolver = playbook_resolver
    app.state.market_state_service = market_state_service
    app.state.morning_data_pull = morning_data_pull
    app.state.broker_adapter = broker_adapter if broker_connected else None
    app.state.market_data = market_data
    app.state.redis_is_stub = redis_is_stub
    app.state.session_calendar = session_calendar
    app.state.risk_manager = risk_manager
    app.state.halt_manager = halt_manager
    app.state.health_governor = health_governor
    app.state.scheduler = scheduler

    logger.info("=" * 60)
    logger.info("TradeOS Futures engine started successfully")
    logger.info("Phase: %s | Domain: %s | Instruments: %s | Broker: %s (%s)",
                settings.BOT_PHASE, settings.TRADING_DOMAIN, settings.PRIMARY_INSTRUMENT,
                settings.BROKER_ADAPTER, "connected" if broker_connected else "offline")
    logger.info("=" * 60)

    config = uvicorn.Config(app, host="0.0.0.0", port=8000, log_level="info", access_log=True)
    server = uvicorn.Server(config)
    try:
        await server.serve()
    finally:
        logger.info("Shutting down...")
        scheduler.stop()
        await market_state_service.stop()
        if market_data:
            await market_data.disconnect()
        if broker_connected:
            await broker_adapter.disconnect()
        await close_pool()
        if redis_client:
            await redis_client.close()


def main() -> None:
    asyncio.run(startup())


if __name__ == "__main__":
    main()
