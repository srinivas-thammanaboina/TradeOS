"""Weekly review for TradeOS Futures."""

import logging
from datetime import date
from engine.domain.ai_policy import check_ai_blackout

logger = logging.getLogger(__name__)


class WeeklyReviewer:
    def __init__(self, settings, db_pool):
        self.settings = settings
        self.db_pool = db_pool

    async def run_weekly_review(self, week_start: date) -> dict:
        check_ai_blackout(self.settings)
        # TODO: Implement weekly review
        return {"status": "not_implemented"}
