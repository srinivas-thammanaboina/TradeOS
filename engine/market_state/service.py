"""
MarketStateService — orchestrates the full market state pipeline:
  1. Fetch latest market data (prices, spreads, volumes)
  2. Merge with morning context (overnight range, gap, prior levels)
  3. Extract features via FeatureExtractor
  4. Classify via MarketStateClassifier
  5. Detect state changes
  6. Write snapshot to DB
  7. Broadcast via callback (WebSocket/Redis)

Runs on a configurable cadence (default 5 min) during RTH.
Also fires on-demand when significant state change detected.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, date
from typing import Callable, Optional

import pytz

from engine.market_state.contracts import MarketStateDecision, MarketStateFeatures
from engine.market_state.classifier import MarketStateClassifier
from engine.market_state.features import FeatureExtractor
from engine.market_state.snapshot_writer import SnapshotWriter

logger = logging.getLogger(__name__)

# Minimum confidence change to trigger an out-of-cadence snapshot
CONFIDENCE_CHANGE_THRESHOLD = 0.2
# Regime change always triggers immediate snapshot


@dataclass
class MorningContext:
    """Pre-computed morning data for the session. Set by morning data pull."""
    prior_settle: Optional[float] = None
    prior_high: Optional[float] = None
    prior_low: Optional[float] = None
    overnight_high: Optional[float] = None
    overnight_low: Optional[float] = None
    gap_ticks: Optional[int] = None
    event_calendar: list[dict] = field(default_factory=list)
    is_event_day: bool = False
    event_type: Optional[str] = None


@dataclass
class LiveMarketData:
    """Current tick-level data for an instrument."""
    last_price: Optional[float] = None
    bid: Optional[float] = None
    ask: Optional[float] = None
    spread: Optional[float] = None
    volume: Optional[int] = None
    timestamp: Optional[datetime] = None


class MarketStateService:
    """
    Central service that owns the market state lifecycle.
    Caches latest decision for fast in-memory access.
    """

    def __init__(
        self,
        feature_extractor: FeatureExtractor,
        classifier: MarketStateClassifier,
        snapshot_writer: SnapshotWriter,
        session_calendar,
        instrument_registry,
        db_pool,
        timezone_str: str = "America/New_York",
        cadence_seconds: int = 300,
    ):
        self.extractor = feature_extractor
        self.classifier = classifier
        self.writer = snapshot_writer
        self.calendar = session_calendar
        self.registry = instrument_registry
        self.db_pool = db_pool
        self.tz = pytz.timezone(timezone_str)
        self.cadence_seconds = cadence_seconds

        # State
        self._morning_context: dict[str, MorningContext] = {}  # root -> context
        self._live_data: dict[str, LiveMarketData] = {}  # root -> data
        self._latest_decision: Optional[MarketStateDecision] = None
        self._latest_snapshot_id: Optional[int] = None
        self._session_id: Optional[int] = None
        self._running = False
        self._task: Optional[asyncio.Task] = None

        # Callbacks
        self._on_state_change: Optional[Callable] = None
        self._on_snapshot: Optional[Callable] = None

    # ── Callbacks ───────────────────────────────────────────────

    def on_state_change(self, callback: Callable) -> None:
        """Called when regime or trade_mode changes."""
        self._on_state_change = callback

    def on_snapshot(self, callback: Callable) -> None:
        """Called on every snapshot write."""
        self._on_snapshot = callback

    # ── Morning Context ─────────────────────────────────────────

    def set_morning_context(self, instrument_root: str, context: MorningContext) -> None:
        """Set pre-computed morning data for an instrument."""
        self._morning_context[instrument_root] = context
        logger.info(
            "Morning context set for %s: settle=%.2f OH=%.2f OL=%.2f gap=%s event=%s",
            instrument_root,
            context.prior_settle or 0,
            context.overnight_high or 0,
            context.overnight_low or 0,
            context.gap_ticks,
            context.event_type,
        )

    # ── Live Data Feed ──────────────────────────────────────────

    def update_live_data(self, instrument_root: str, data: dict) -> None:
        """
        Called by market data callback on every quote tick.
        Updates cached live data AND feeds the feature extractor's rolling buffer.
        """
        live = self._live_data.get(instrument_root, LiveMarketData())
        live.last_price = data.get("last") or data.get("mid") or live.last_price
        live.bid = data.get("bid") or live.bid
        live.ask = data.get("ask") or live.ask
        live.spread = data.get("spread") or live.spread
        live.volume = data.get("volume") or live.volume
        live.timestamp = datetime.now(self.tz)
        self._live_data[instrument_root] = live

        # Feed rolling price buffer for trend/volatility features
        if live.last_price and self.extractor:
            self.extractor.record_tick(instrument_root, live.last_price, live.timestamp)

    # ── Compute Pipeline ────────────────────────────────────────

    async def compute_state(self, instrument_root: str = "MES") -> MarketStateDecision:
        """
        Run the full pipeline: extract features → classify → detect change → write snapshot.
        Returns the classification decision.
        """
        morning = self._morning_context.get(instrument_root, MorningContext())
        live = self._live_data.get(instrument_root, LiveMarketData())
        now = datetime.now(self.tz)

        # CR2-3: Guard against zero/null price — return safe default, skip DB write
        if live.last_price is None or live.last_price <= 0:
            logger.warning(
                "No valid live price for %s (last_price=%s) — returning blocked decision",
                instrument_root, live.last_price,
            )
            return MarketStateDecision(
                regime="transitional",
                trade_mode="blocked",
                reason_codes=["no_live_price"],
            )

        # CR2-4: Compute quote age from live timestamp
        quote_age_ms = None
        if live.timestamp:
            delta = now - live.timestamp
            quote_age_ms = int(delta.total_seconds() * 1000)

        # Build event calendar from morning context
        event_calendar = []
        if morning.is_event_day:
            # CR2-5: Use actual blackout windows instead of always marking active
            in_blackout = False
            if self.calendar and hasattr(self.calendar, 'is_in_event_blackout'):
                blackout_result = self.calendar.is_in_event_blackout(morning.event_type, now)
                in_blackout = getattr(blackout_result, 'in_blackout', False) if blackout_result else False
            else:
                # Fallback: if no blackout method, assume active (preserve old behavior)
                in_blackout = True

            event_calendar.append({
                "type": morning.event_type,
                "active": in_blackout,
            })

        # Check session calendar for event blackouts
        session_tag = self.calendar.get_current_session_tag(now) if self.calendar else None

        # Extract features
        features = self.extractor.extract(
            symbol_root=instrument_root,
            current_price=live.last_price,
            prior_settle=morning.prior_settle,
            prior_high=morning.prior_high,
            prior_low=morning.prior_low,
            overnight_high=morning.overnight_high,
            overnight_low=morning.overnight_low,
            current_spread=live.spread,
            quote_age_ms=quote_age_ms,
            event_calendar=event_calendar,
        )

        # Add session-level context to features
        if self.calendar:
            session_mode = self.calendar.get_session_mode(now)
            if session_mode == "blocked":
                features.spread_quality_flag = "unstable"  # Force no-trade in blocked windows

        # Classify
        decision = self.classifier.classify(features)

        # Detect state change
        state_changed = False
        if self._latest_decision:
            if decision.regime != self._latest_decision.regime:
                state_changed = True
                logger.info(
                    "REGIME CHANGE: %s -> %s (confidence %.2f)",
                    self._latest_decision.regime, decision.regime, decision.confidence,
                )
            elif decision.trade_mode != self._latest_decision.trade_mode:
                state_changed = True
                logger.info(
                    "TRADE MODE CHANGE: %s -> %s",
                    self._latest_decision.trade_mode, decision.trade_mode,
                )
            elif abs(decision.confidence - self._latest_decision.confidence) > CONFIDENCE_CHANGE_THRESHOLD:
                state_changed = True

        # Write snapshot
        if self._session_id:
            snapshot_id = await self.writer.write_snapshot(self._session_id, decision)
            self._latest_snapshot_id = snapshot_id

            if self._on_snapshot:
                await self._fire_callback(self._on_snapshot, {
                    "snapshot_id": snapshot_id,
                    "regime": decision.regime,
                    "trade_mode": decision.trade_mode,
                    "confidence": decision.confidence,
                    "reason_codes": decision.reason_codes,
                    "session_tag": session_tag,
                })

        # Fire state change callback
        if state_changed and self._on_state_change:
            await self._fire_callback(self._on_state_change, {
                "event": "market_state_change",
                "regime": decision.regime,
                "trade_mode": decision.trade_mode,
                "confidence": decision.confidence,
                "reason_codes": decision.reason_codes,
                "previous_regime": self._latest_decision.regime if self._latest_decision else None,
                "previous_trade_mode": self._latest_decision.trade_mode if self._latest_decision else None,
            })

        self._latest_decision = decision
        return decision

    # ── Cadence Loop ────────────────────────────────────────────

    async def start(self, session_id: int, instruments: list[str] = None) -> None:
        """Start the periodic market state computation loop."""
        self._session_id = session_id
        self._running = True
        instruments = instruments or ["MES"]
        self._task = asyncio.create_task(self._cadence_loop(instruments[0]))
        logger.info("MarketStateService started for session %d, cadence=%ds", session_id, self.cadence_seconds)

    async def stop(self) -> None:
        """Stop the cadence loop."""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("MarketStateService stopped")

    async def _cadence_loop(self, primary_instrument: str) -> None:
        """Run market state computation on cadence."""
        while self._running:
            try:
                await self.compute_state(primary_instrument)
                await asyncio.sleep(self.cadence_seconds)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("MarketStateService cadence error: %s", e)
                await asyncio.sleep(30)  # Backoff on error

    # ── Accessors ───────────────────────────────────────────────

    @property
    def latest_decision(self) -> Optional[MarketStateDecision]:
        return self._latest_decision

    @property
    def latest_snapshot_id(self) -> Optional[int]:
        return self._latest_snapshot_id

    @property
    def current_regime(self) -> Optional[str]:
        return self._latest_decision.regime if self._latest_decision else None

    @property
    def current_trade_mode(self) -> Optional[str]:
        return self._latest_decision.trade_mode if self._latest_decision else None

    def is_trading_allowed(self) -> bool:
        """Quick check if current state allows any trading."""
        if not self._latest_decision:
            return False  # No state yet — default safe
        return self._latest_decision.trade_mode in ("full", "reduced")

    def is_blocked(self) -> bool:
        """Check if current state blocks all trading."""
        if not self._latest_decision:
            return True
        return self._latest_decision.trade_mode == "blocked"

    # ── Helpers ─────────────────────────────────────────────────

    async def _fire_callback(self, callback: Callable, data: dict) -> None:
        """Fire a callback, handling both sync and async."""
        try:
            result = callback(data)
            if asyncio.iscoroutine(result):
                await result
        except Exception as e:
            logger.error("MarketStateService callback error: %s", e)
