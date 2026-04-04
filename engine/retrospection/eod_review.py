"""
End-of-day review for TradeOS Futures.
Runs after RTH close, uses Claude AI for analysis.
"""

import logging
from datetime import date

from engine.domain.ai_policy import check_ai_blackout

logger = logging.getLogger(__name__)


class EODReviewer:
    """Runs Claude-assisted EOD review. Only outside market hours."""

    def __init__(self, settings, db_pool):
        self.settings = settings
        self.db_pool = db_pool

    async def run_eod_review(self, session_date: date) -> dict:
        """Run EOD review for a session. Returns review content dict."""
        check_ai_blackout(self.settings)
        logger.info("Running EOD review for %s", session_date)
        # TODO: Implement Claude-based EOD review for futures
        return {"status": "not_implemented"}
