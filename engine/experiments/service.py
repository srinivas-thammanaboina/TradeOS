"""
Experiment engine for TradeOS — governs all proposed improvements.
No playbook/rule promotion without experiment evidence or explicit operator override.
"""

import logging
from datetime import date
from typing import Optional

logger = logging.getLogger(__name__)


class ExperimentService:
    """Manages experiment lifecycle: proposed -> observing -> running -> succeeded/failed."""

    def __init__(self, db_pool):
        self.db_pool = db_pool

    async def create_experiment(
        self, code: str, title: str, hypothesis: str,
        target_metric: str, playbook_id: Optional[int] = None,
        success_criteria: Optional[str] = None,
        stop_criteria: Optional[str] = None,
    ) -> int:
        """Create a new experiment. Returns experiment ID."""
        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(
                """INSERT INTO experiments
                   (experiment_code, title, hypothesis, target_metric,
                    linked_playbook_id, success_criteria, stop_criteria)
                   VALUES ($1, $2, $3, $4, $5, $6, $7) RETURNING id""",
                code, title, hypothesis, target_metric,
                playbook_id, success_criteria, stop_criteria,
            )
        return row["id"]

    async def get_active_experiments(self) -> list[dict]:
        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM experiments WHERE status IN ('observing', 'running') ORDER BY created_at"
            )
        return [dict(r) for r in rows]

    async def update_status(self, experiment_id: int, new_status: str) -> None:
        async with self.db_pool.acquire() as conn:
            await conn.execute(
                "UPDATE experiments SET status = $1 WHERE id = $2",
                new_status, experiment_id,
            )
