"""
Debate engine for TradeOS — manages hypothesis lifecycle.
"""

import logging
from datetime import date
from typing import Optional

from engine.domain.ai_policy import check_ai_blackout

logger = logging.getLogger(__name__)


class DebateEngine:
    def __init__(self, settings, db_pool):
        self.settings = settings
        self.db_pool = db_pool

    async def process_trader_response(
        self, item_id: int, response: str, notes: Optional[str] = None
    ) -> Optional[str]:
        """Process trader response. Returns rebuttal text if applicable."""
        check_ai_blackout(self.settings)
        # TODO: Generate rebuttal using Claude
        return None

    async def finalize_debate_item(self, item_id: int, outcome: str) -> None:
        """Finalize a debate item with the given outcome."""
        async with self.db_pool.acquire() as conn:
            await conn.execute(
                "UPDATE debate_items SET status = $1, resolved_at = NOW() WHERE id = $2",
                outcome, item_id,
            )

    async def open_trader_debate(self, proposal: str, session_date: date) -> int:
        """Open a trader-initiated debate item."""
        async with self.db_pool.acquire() as conn:
            # Check limits
            open_count = await conn.fetchval(
                "SELECT COUNT(*) FROM debate_items WHERE status = 'open'"
            )
            if open_count >= self.settings.DEBATE_MAX_OPEN_ITEMS:
                raise ValueError(f"Max open debate items reached ({self.settings.DEBATE_MAX_OPEN_ITEMS})")

            row = await conn.fetchrow(
                """INSERT INTO debate_items (session_date, proposal, source, status)
                   VALUES ($1, $2, 'trader', 'open') RETURNING id""",
                session_date, proposal,
            )
        return row["id"]
