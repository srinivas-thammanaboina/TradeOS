"""Pattern library — query past sessions for retrieval."""

import logging

logger = logging.getLogger(__name__)


class PatternLibrary:
    def __init__(self, db_pool):
        self.db_pool = db_pool

    async def get_all_sessions(self, limit: int = 100) -> list[dict]:
        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM pattern_sessions ORDER BY session_date DESC LIMIT $1", limit
            )
        return [dict(r) for r in rows]
