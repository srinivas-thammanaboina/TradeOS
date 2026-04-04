"""
Halt manager for TradeOS Futures — persists daily halt state to DB.
"""

import logging
from datetime import date

logger = logging.getLogger(__name__)


class HaltManager:
    """Manages daily halt state in the database."""

    def __init__(self, db_pool):
        self.db_pool = db_pool

    async def set_halt(self, session_date: date, reason: str) -> None:
        """Set daily halt."""
        async with self.db_pool.acquire() as conn:
            await conn.execute(
                "UPDATE daily_sessions SET halted = TRUE, halt_reason = $1 WHERE session_date = $2",
                reason, session_date,
            )
        logger.warning("DAILY HALT SET: %s — %s", session_date, reason)

    async def is_halted(self, session_date: date) -> bool:
        """Check if session is halted."""
        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT halted FROM daily_sessions WHERE session_date = $1",
                session_date,
            )
        return row["halted"] if row else False

    async def clear_halt(self, session_date: date) -> None:
        """Clear halt (new session)."""
        async with self.db_pool.acquire() as conn:
            await conn.execute(
                "UPDATE daily_sessions SET halted = FALSE, halt_reason = NULL WHERE session_date = $1",
                session_date,
            )
