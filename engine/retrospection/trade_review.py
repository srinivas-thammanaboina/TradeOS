"""Per-trade review for TradeOS Futures."""

import logging
from engine.domain.ai_policy import check_ai_blackout

logger = logging.getLogger(__name__)


class TradeReviewer:
    def __init__(self, settings, db_pool):
        self.settings = settings
        self.db_pool = db_pool

    async def review_trade(self, position_id: int) -> dict:
        check_ai_blackout(self.settings)
        # TODO: Implement per-trade review
        return {"status": "not_implemented"}
