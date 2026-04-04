"""
AI policy — shared blackout enforcement for TradeOS.
No AI in the live execution hot path.
"""

from datetime import datetime

import pytz


class AIBlackoutError(Exception):
    """Raised when an AI call is attempted during the blackout window."""
    pass


def check_ai_blackout(settings) -> None:
    """
    Check if current time is within AI blackout window.
    Raises AIBlackoutError if in blackout.
    Call this as the FIRST line of any function that makes Claude API calls.
    """
    tz = pytz.timezone(settings.TIMEZONE)
    now = datetime.now(tz).time()
    if settings.AI_BLACKOUT_START <= now <= settings.AI_BLACKOUT_END:
        raise AIBlackoutError(
            f"AI calls are blocked during market hours "
            f"({settings.AI_BLACKOUT_START}–{settings.AI_BLACKOUT_END} ET). "
            f"Current time: {now}"
        )
