"""
Morning data pull — fetches overnight range, prior settle, gap, and event calendar.
Runs at 08:00 ET to prepare MorningContext for the market state engine.
Uses IBKR historical data for prior session levels.
"""

import logging
from datetime import date, datetime, time, timedelta
from typing import Optional

import pytz

from engine.market_state.service import MorningContext

logger = logging.getLogger(__name__)


class MorningDataPull:
    """
    Fetches pre-session data from IBKR and computes morning context.
    Called by scheduler at 08:00 ET before market open.
    """

    def __init__(
        self,
        market_data_adapter,
        instrument_registry,
        session_calendar,
        rollover_service=None,
        timezone_str: str = "America/New_York",
    ):
        self.data = market_data_adapter
        self.registry = instrument_registry
        self.calendar = session_calendar
        self.rollover_service = rollover_service
        self.tz = pytz.timezone(timezone_str)

    async def pull(self, instrument_root: str, session_date: date) -> MorningContext:
        """
        Fetch all morning data for an instrument and build MorningContext.
        Falls back gracefully if data is unavailable.
        """
        ctx = MorningContext()
        spec = self.registry.get(instrument_root)
        tick_size = float(spec.tick_size) if spec else 0.25

        # Get the active contract symbol via rollover service
        concrete_symbol = None
        if self.rollover_service:
            try:
                concrete_symbol = await self.rollover_service.resolve_front_contract(instrument_root)
                logger.info("%s resolved concrete contract: %s", instrument_root, concrete_symbol)
            except Exception as e:
                logger.warning("Rollover resolution failed for %s, using root: %s", instrument_root, e)
                concrete_symbol = None

        # 1. Fetch prior session bars (yesterday's RTH)
        prior_date = self._get_prior_trading_date(session_date)
        prior_bars = await self._fetch_bars_safe(
            instrument_root, concrete_symbol, prior_date, prior_date, "1 day"
        )

        if prior_bars:
            last_bar = prior_bars[-1]
            ctx.prior_settle = last_bar.get("close")
            ctx.prior_high = last_bar.get("high")
            ctx.prior_low = last_bar.get("low")
            logger.info(
                "%s prior session: settle=%.2f high=%.2f low=%.2f",
                instrument_root,
                ctx.prior_settle or 0, ctx.prior_high or 0, ctx.prior_low or 0,
            )

        # 2. Fetch overnight range (Globex session) — need non-RTH data
        overnight_bars = await self._fetch_bars_safe(
            instrument_root, concrete_symbol, prior_date, session_date, "1 min", use_rth=False
        )

        if overnight_bars:
            # Filter to overnight hours only (after 18:00 prior day through 09:00 today)
            overnight_prices = []
            for bar in overnight_bars:
                try:
                    ts = bar.get("timestamp", "")
                    if isinstance(ts, str) and len(ts) >= 16:
                        bar_hour = int(ts[11:13])
                        bar_date_str = ts[:10]
                        # Prior day after 18:00 or today before 09:00
                        if bar_date_str == str(prior_date) and bar_hour >= 18:
                            overnight_prices.extend([bar["high"], bar["low"]])
                        elif bar_date_str == str(session_date) and bar_hour < 9:
                            overnight_prices.extend([bar["high"], bar["low"]])
                except (ValueError, KeyError):
                    continue

            if overnight_prices:
                ctx.overnight_high = max(overnight_prices)
                ctx.overnight_low = min(overnight_prices)
                logger.info(
                    "%s overnight: high=%.2f low=%.2f",
                    instrument_root, ctx.overnight_high, ctx.overnight_low,
                )

        # 3. Compute gap — use last overnight bar's close as reference
        if ctx.prior_settle and ctx.overnight_high and ctx.overnight_low:
            last_overnight = None
            if overnight_bars:
                last_overnight = overnight_bars[-1].get("close")
            if last_overnight is None:
                # Fallback: midpoint of overnight range
                last_overnight = ctx.overnight_low + (ctx.overnight_high - ctx.overnight_low) / 2.0
            gap_points = last_overnight - ctx.prior_settle
            ctx.gap_ticks = int(gap_points / tick_size) if tick_size > 0 else 0

        # 4. Check economic calendar
        if self.calendar:
            events = await self.calendar.get_economic_events(session_date)
            ctx.event_calendar = events

            # Check for Tier-1 events
            tier1_types = self.calendar.get_tier1_event_types() if hasattr(self.calendar, "get_tier1_event_types") else []
            for event in events:
                if event.get("type") in tier1_types:
                    ctx.is_event_day = True
                    ctx.event_type = event.get("type")
                    logger.info("%s EVENT DAY: %s", instrument_root, ctx.event_type)
                    break

        return ctx

    async def pull_all(self, instruments: list[str], session_date: date) -> dict[str, MorningContext]:
        """Pull morning data for all instruments."""
        results = {}
        for root in instruments:
            try:
                ctx = await self.pull(root, session_date)
                results[root] = ctx
            except Exception as e:
                logger.error("Morning data pull failed for %s: %s", root, e)
                results[root] = MorningContext()
        return results

    # ── Helpers ─────────────────────────────────────────────────

    async def _fetch_bars_safe(
        self, root: str, concrete: Optional[str], start: date, end: date, timeframe: str,
        use_rth: bool = True,
    ) -> list[dict]:
        """Fetch historical bars with error handling."""
        if not self.data:
            return []
        try:
            symbol = concrete or root
            return await self.data.get_historical_bars(symbol, timeframe, start, end, use_rth=use_rth)
        except Exception as e:
            logger.warning("Failed to fetch bars for %s: %s", root, e)
            return []

    def _get_prior_trading_date(self, current_date: date) -> date:
        """Get the prior trading date (skip weekends)."""
        d = current_date - timedelta(days=1)
        while d.weekday() >= 5:  # Skip Saturday(5) and Sunday(6)
            d -= timedelta(days=1)
        return d
