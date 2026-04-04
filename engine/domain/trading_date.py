"""Timezone-aware trading date helper."""

from datetime import date, datetime
import pytz


def trading_date_today(tz_str: str = "America/New_York") -> date:
    """Get today's date in the configured trading timezone."""
    tz = pytz.timezone(tz_str)
    return datetime.now(tz).date()
