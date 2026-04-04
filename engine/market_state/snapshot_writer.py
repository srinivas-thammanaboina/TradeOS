"""
Persists market state snapshots to DB.
"""

import json
import logging
from dataclasses import asdict
from datetime import datetime

from engine.market_state.contracts import MarketStateDecision

logger = logging.getLogger(__name__)


class SnapshotWriter:
    """Writes market state snapshots to the database."""

    def __init__(self, db_pool):
        self.db_pool = db_pool

    async def write_snapshot(self, session_id: int, decision: MarketStateDecision) -> int:
        """Write a market state snapshot. Returns the snapshot ID."""
        features_dict = asdict(decision.features) if decision.features else None
        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(
                """INSERT INTO market_state_snapshots
                   (session_id, snapshot_time, regime, confidence, trade_mode,
                    features_json, reason_codes)
                   VALUES ($1, $2, $3, $4, $5, $6, $7)
                   RETURNING id""",
                session_id, datetime.utcnow(), decision.regime,
                decision.confidence, decision.trade_mode,
                json.dumps(features_dict) if features_dict else None,
                json.dumps(decision.reason_codes),
            )
        snapshot_id = row["id"]
        logger.info("Market state snapshot written: id=%d regime=%s mode=%s",
                     snapshot_id, decision.regime, decision.trade_mode)
        return snapshot_id
