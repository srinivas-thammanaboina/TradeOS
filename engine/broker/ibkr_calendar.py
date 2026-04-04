"""
IBKR Calendar Adapter + Session Calendar Service.
Loads session windows from YAML, provides current session tag, event blackout status.
"""

import logging
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Optional

import pytz
import yaml

from engine.broker.adapter import CalendarAdapter
from engine.domain.enums import SessionTag

logger = logging.getLogger(__name__)

RULES_DIR = Path(__file__).parent.parent / "rules"


def _parse_time(s: str) -> time:
    parts = s.split(":")
    return time(int(parts[0]), int(parts[1]))


class SessionCalendarService(CalendarAdapter):
    """
    Combines IBKR calendar queries with local session_windows.yaml config.
    Provides: current session tag, event blackout, holiday detection.
    """

    def __init__(self, ib_adapter=None, timezone_str: str = "America/New_York"):
        self.ib = ib_adapter
        self.tz = pytz.timezone(timezone_str)
        self._windows: list[dict] = []
        self._event_blackouts: dict = {}
        self._special_days: dict = {}

    def load_config(self) -> None:
        """Load session windows and event blackouts from YAML."""
        path = RULES_DIR / "session_windows.yaml"
        if not path.exists():
            logger.warning("session_windows.yaml not found — using defaults")
            return

        with open(path) as f:
            data = yaml.safe_load(f)

        # Parse session windows
        windows_config = data.get("index_futures", {}).get("windows", {})
        self._windows = []
        for name, cfg in windows_config.items():
            self._windows.append({
                "name": name,
                "start": _parse_time(cfg["start"]),
                "end": _parse_time(cfg["end"]),
                "default_mode": cfg.get("default_mode", "full"),
                "playbook_eligibility": cfg.get("playbook_eligibility", "state_dependent"),
            })

        # Parse event blackouts
        self._event_blackouts = data.get("event_blackouts", {})

        # Parse special days
        self._special_days = data.get("index_futures", {}).get("special_days", {})

        logger.info("Session calendar loaded: %d windows, %d event tiers",
                     len(self._windows), len(self._event_blackouts))

    def get_current_session_tag(self, now: Optional[datetime] = None) -> str:
        """Get the current session window tag based on time."""
        if now is None:
            now = datetime.now(self.tz)
        current_time = now.time()

        for window in self._windows:
            start = window["start"]
            end = window["end"]

            # Handle overnight window that crosses midnight
            if start > end:
                if current_time >= start or current_time < end:
                    return window["name"]
            else:
                if start <= current_time < end:
                    return window["name"]

        return "post_close_maintenance"

    def get_session_mode(self, now: Optional[datetime] = None) -> str:
        """Get the default trading mode for current session window."""
        tag = self.get_current_session_tag(now)
        for window in self._windows:
            if window["name"] == tag:
                return window["default_mode"]
        return "blocked"

    def get_playbook_eligibility(self, now: Optional[datetime] = None) -> str:
        """Get playbook eligibility constraint for current window."""
        tag = self.get_current_session_tag(now)
        for window in self._windows:
            if window["name"] == tag:
                return window["playbook_eligibility"]
        return "none"

    def is_in_event_blackout(
        self, event_type: str, event_time_et: time, now: Optional[datetime] = None
    ) -> dict:
        """
        Check if we're in a blackout window for an event.
        Returns: {"in_blackout": bool, "phase": "pre"|"during"|"post"|"none", "minutes_remaining": int}
        """
        if now is None:
            now = datetime.now(self.tz)
        current_time = now.time()

        # Find the tier for this event
        for tier_name, tier_cfg in self._event_blackouts.items():
            if event_type in tier_cfg.get("event_types", []):
                pre_minutes = tier_cfg.get("pre_event_blackout_minutes", 0)
                post_minutes = tier_cfg.get("post_event_cooldown_minutes", 0)

                # Calculate blackout boundaries (timezone-aware)
                event_dt = datetime.combine(now.date(), event_time_et)
                if now.tzinfo is not None:
                    event_dt = self.tz.localize(event_dt)
                pre_start = event_dt - timedelta(minutes=pre_minutes)
                post_end = event_dt + timedelta(minutes=post_minutes)

                if now < pre_start:
                    return {"in_blackout": False, "phase": "none", "minutes_remaining": 0}
                elif now < event_dt:
                    remaining = int((event_dt - now).total_seconds() / 60)
                    return {"in_blackout": True, "phase": "pre", "minutes_remaining": remaining}
                elif now < post_end:
                    remaining = int((post_end - now).total_seconds() / 60)
                    return {
                        "in_blackout": True, "phase": "post", "minutes_remaining": remaining,
                        "require_normalized_spreads": tier_cfg.get("require_normalized_spreads_for_reentry", True),
                    }
                else:
                    return {"in_blackout": False, "phase": "none", "minutes_remaining": 0}

        return {"in_blackout": False, "phase": "none", "minutes_remaining": 0}

    def should_flatten_for_event(self, event_type: str) -> bool:
        """Check if positions should be flattened before this event type."""
        for tier_cfg in self._event_blackouts.values():
            if event_type in tier_cfg.get("event_types", []):
                return tier_cfg.get("flatten_before_event", False)
        return False

    def get_tier1_event_types(self) -> list[str]:
        """Get list of Tier-1 event types."""
        tier1 = self._event_blackouts.get("tier1", {})
        return tier1.get("event_types", [])

    # ── CalendarAdapter interface ───────────────────────────────

    async def is_market_open_today(self) -> bool:
        """Check if futures market is open today."""
        # Futures trade nearly every day except certain holidays
        today = date.today()
        # Saturday check
        if today.weekday() == 5:  # Saturday
            return False
        # TODO: Check IBKR calendar for holidays
        return True

    async def get_session_schedule(self, target_date: date) -> dict:
        """Get session schedule for a date."""
        return {
            "date": target_date.isoformat(),
            "windows": [
                {"name": w["name"], "start": str(w["start"]), "end": str(w["end"]), "mode": w["default_mode"]}
                for w in self._windows
            ],
            "is_holiday": False,
            "is_half_day": False,
        }

    async def get_economic_events(self, target_date: date) -> list[dict]:
        """Get economic events for a date. Placeholder — needs event calendar data source."""
        # TODO: Load from economic_calendar.csv or external API
        return []
