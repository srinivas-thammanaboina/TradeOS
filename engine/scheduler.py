"""
Scheduler — orchestrates all daily and weekly jobs for TradeOS Futures.
All scheduled times in America/New_York via pytz.
Phase 2: Wired to MarketStateService and MorningDataPull.
"""

import asyncio
import logging
from datetime import date, datetime, time

import pytz
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from engine.config import Settings
from engine.domain.enums import BotPhase

logger = logging.getLogger(__name__)


class EngineScheduler:
    """Manages all scheduled jobs for the TradeOS Futures engine."""

    def __init__(
        self,
        settings: Settings,
        db_pool,
        market_state_service=None,
        morning_data_pull=None,
        session_calendar=None,
        broadcast_fn=None,
    ):
        self.settings = settings
        self.db_pool = db_pool
        self.market_state_svc = market_state_service
        self.morning_pull = morning_data_pull
        self.calendar = session_calendar
        self.broadcast = broadcast_fn  # async fn to broadcast WS events

        self.tz = pytz.timezone(settings.TIMEZONE)
        self.scheduler = AsyncIOScheduler(timezone=self.tz)
        self._is_market_day = False
        self._session_id = None

    def setup_jobs(self) -> None:
        """Register all scheduled jobs."""

        self.scheduler.add_job(
            self._check_market_calendar,
            CronTrigger(hour=7, minute=50, timezone=self.tz),
            id="market_calendar_check", replace_existing=True,
        )

        self.scheduler.add_job(
            self._morning_data_pull,
            CronTrigger(hour=8, minute=0, timezone=self.tz),
            id="morning_data_pull", replace_existing=True,
        )

        self.scheduler.add_job(
            self._plan_generation,
            CronTrigger(hour=8, minute=5, timezone=self.tz),
            id="plan_generation", replace_existing=True,
        )

        self.scheduler.add_job(
            self._precondition_checks,
            CronTrigger(hour=9, minute=0, timezone=self.tz),
            id="precondition_checks", replace_existing=True,
        )

        self.scheduler.add_job(
            self._approval_deadline,
            CronTrigger(hour=9, minute=25, timezone=self.tz),
            id="approval_deadline", replace_existing=True,
        )

        # 09:30 — RTH open: start execution engine + market state service
        self.scheduler.add_job(
            self._start_execution_engine,
            CronTrigger(hour=9, minute=30, timezone=self.tz),
            id="rth_open", replace_existing=True,
        )

        self.scheduler.add_job(
            self._pre_close_check,
            CronTrigger(hour=15, minute=45, timezone=self.tz),
            id="pre_close_check", replace_existing=True,
        )

        # 16:00 — RTH close: stop market state service, flatten positions
        self.scheduler.add_job(
            self._rth_close,
            CronTrigger(hour=16, minute=0, timezone=self.tz),
            id="rth_close", replace_existing=True,
        )

        self.scheduler.add_job(
            self._eod_review,
            CronTrigger(hour=16, minute=15, timezone=self.tz),
            id="eod_review", replace_existing=True,
        )

        self.scheduler.add_job(
            self._weekly_review,
            CronTrigger(day_of_week="sun", hour=18, minute=0, timezone=self.tz),
            id="weekly_review", replace_existing=True,
        )

        logger.info("All scheduled jobs registered")

    def start(self) -> None:
        self.scheduler.start()
        logger.info("Scheduler started")

    def stop(self) -> None:
        self.scheduler.shutdown()
        logger.info("Scheduler stopped")

    # ── Job Implementations ─────────────────────────────────────

    async def _check_market_calendar(self) -> None:
        """07:50 — Check if futures market is open today."""
        logger.info("Running market calendar check")

        if self.calendar:
            self._is_market_day = await self.calendar.is_market_open_today()
        else:
            self._is_market_day = True  # Default: futures trade most days

        if not self._is_market_day:
            logger.info("Market is closed today — all trading jobs will skip")
            return

        today = date.today()
        phase = await self._resolve_current_phase()
        async with self.db_pool.acquire() as conn:
            existing = await conn.fetchrow(
                "SELECT id FROM daily_sessions WHERE session_date = $1", today
            )
            if not existing:
                await conn.execute(
                    """INSERT INTO daily_sessions (session_date, phase, market_type)
                       VALUES ($1, $2, $3)""",
                    today, phase.value, "full_day",
                )
                logger.info("Daily session created: %s, phase=%s", today, phase.value)

            row = await conn.fetchrow(
                "SELECT id FROM daily_sessions WHERE session_date = $1", today
            )
            if row:
                self._session_id = row["id"]

    async def _morning_data_pull(self) -> None:
        """08:00 — Pull overnight data, settlement, gaps. Feed into MarketStateService."""
        if not self._is_market_day:
            return
        logger.info("Running morning data pull")

        if not self.morning_pull:
            logger.warning("Morning data pull not configured — skipping")
            return

        today = date.today()
        instruments = self.settings.DEFAULT_INSTRUMENTS.split(",")

        contexts = await self.morning_pull.pull_all(instruments, today)

        # Feed morning context into market state service
        if self.market_state_svc:
            for root, ctx in contexts.items():
                self.market_state_svc.set_morning_context(root, ctx)
            logger.info("Morning context loaded for %d instruments", len(contexts))

            # Run first market state snapshot
            if self._session_id:
                primary = instruments[0].strip()
                decision = await self.market_state_svc.compute_state(primary)
                logger.info(
                    "Initial market state: regime=%s mode=%s confidence=%.2f",
                    decision.regime, decision.trade_mode, decision.confidence,
                )

                # Update session with regime tag
                async with self.db_pool.acquire() as conn:
                    await conn.execute(
                        "UPDATE daily_sessions SET regime_tag = $1, trade_mode = $2 WHERE id = $3",
                        decision.regime, decision.trade_mode, self._session_id,
                    )

    async def _plan_generation(self) -> None:
        """08:05 — Plan generation. Student: skip. Apprentice+: auto-generate."""
        if not self._is_market_day:
            return
        phase = await self._resolve_current_phase()
        if phase == BotPhase.STUDENT:
            logger.info("Plan generation skipped — Student phase")
            return
        logger.info("Plan generation — Apprentice+ mode (to be implemented)")

    async def _precondition_checks(self) -> None:
        """09:00 — Run precondition checks."""
        if not self._is_market_day:
            return
        logger.info("Running precondition checks for %s", date.today())

    async def _approval_deadline(self) -> None:
        """09:25 — Plan approval deadline."""
        if not self._is_market_day:
            return
        logger.info("Approval deadline reached")

    async def _start_execution_engine(self) -> None:
        """09:30 — Start execution engine + market state cadence loop."""
        if not self._is_market_day:
            return

        logger.info("RTH open — starting market state cadence loop")

        # Start market state service cadence loop
        if self.market_state_svc and self._session_id:
            instruments = self.settings.DEFAULT_INSTRUMENTS.split(",")
            await self.market_state_svc.start(
                session_id=self._session_id,
                instruments=[i.strip() for i in instruments],
            )

        # Broadcast RTH open event
        if self.broadcast:
            await self.broadcast({
                "event": "rth_open",
                "session_id": self._session_id,
                "timestamp": datetime.now(self.tz).isoformat(),
            })

        # TODO: Start execution engine (Phase 5)

    async def _pre_close_check(self) -> None:
        """15:45 — Pre-close risk check."""
        if not self._is_market_day:
            return
        logger.info("Pre-close risk check — reviewing open positions")

        # Run a final market state snapshot before close
        if self.market_state_svc:
            primary = self.settings.DEFAULT_INSTRUMENTS.split(",")[0].strip()
            decision = await self.market_state_svc.compute_state(primary)
            logger.info("Pre-close state: regime=%s mode=%s", decision.regime, decision.trade_mode)

    async def _rth_close(self) -> None:
        """16:00 — RTH close. Stop market state. Flatten if FLAT_BY_EOD."""
        if not self._is_market_day:
            return

        # Stop market state cadence
        if self.market_state_svc:
            await self.market_state_svc.stop()
            logger.info("Market state service stopped")

        if self.settings.FLAT_BY_EOD:
            logger.warning("16:00 RTH close — flattening all positions (FLAT_BY_EOD=true)")
            # TODO: Flatten all positions via execution engine

        # Close the session
        today = date.today()
        async with self.db_pool.acquire() as conn:
            await conn.execute(
                "UPDATE daily_sessions SET closed_at = NOW() WHERE session_date = $1",
                today,
            )

        # Broadcast RTH close event
        if self.broadcast:
            await self.broadcast({
                "event": "rth_close",
                "session_id": self._session_id,
                "timestamp": datetime.now(self.tz).isoformat(),
            })

    async def _eod_review(self) -> None:
        """16:15 — End of day review."""
        if not self._is_market_day:
            return
        logger.info("Running EOD review for %s", date.today())

    async def _weekly_review(self) -> None:
        """Sunday 18:00 — Weekly review."""
        logger.info("Running weekly review")

    # ── Phase Resolution ────────────────────────────────────────

    async def _resolve_current_phase(self) -> BotPhase:
        """Derive phase from DB state."""
        async with self.db_pool.acquire() as conn:
            override = await conn.fetchrow(
                """SELECT details FROM operator_actions
                   WHERE action_type = 'phase_override' AND target_type = 'phase'
                   ORDER BY created_at DESC LIMIT 1"""
            )
            if override and override["details"]:
                phase_str = override["details"].get("phase")
                if phase_str:
                    try:
                        return BotPhase(phase_str)
                    except ValueError:
                        pass

            count = await conn.fetchval(
                "SELECT COUNT(*) FROM daily_sessions WHERE closed_at IS NOT NULL"
            ) or 0

            if count == 0:
                return BotPhase(self.settings.BOT_PHASE.lower())
            if count >= 30:
                return BotPhase.APPRENTICE
            return BotPhase.STUDENT
