"""Regime-aware memory retrieval scoring."""

import logging
from typing import Optional

logger = logging.getLogger(__name__)


class MemoryRetriever:
    def __init__(self, db_pool):
        self.db_pool = db_pool

    async def retrieve_top_sessions(
        self, current_regime: Optional[str] = None, top_n: int = 10
    ) -> list[dict]:
        """Retrieve top-N relevant sessions scored by regime match and recency."""
        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch(
                """SELECT * FROM pattern_sessions
                   ORDER BY recency_weight DESC, session_date DESC
                   LIMIT $1""",
                top_n,
            )
        # TODO: Implement regime-aware scoring
        return [dict(r) for r in rows]
