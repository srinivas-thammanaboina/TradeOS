"""Centralized runtime phase resolution."""

import logging
from engine.domain.enums import BotPhase

logger = logging.getLogger(__name__)


async def resolve_current_phase(db_pool, fallback_phase: str = "student") -> BotPhase:
    """Single authoritative phase resolution from DB state."""
    async with db_pool.acquire() as conn:
        override = await conn.fetchrow(
            """SELECT details FROM operator_actions
               WHERE action_type = 'phase_override' AND target_type = 'phase'
               ORDER BY created_at DESC LIMIT 1"""
        )
        if override and override["details"]:
            phase_str = override["details"].get("phase")
            if phase_str:
                try:
                    return BotPhase(phase_str)
                except ValueError:
                    pass

        count = await conn.fetchval(
            "SELECT COUNT(*) FROM daily_sessions WHERE closed_at IS NOT NULL"
        ) or 0

        if count == 0:
            return BotPhase(fallback_phase.lower())
        # NOTE: Session count is a floor requirement only. Full competence-gated
        # promotion requires readiness scores (execution reliability, plan accuracy,
        # slippage stability, reconciliation cleanliness, anomaly rate) which are
        # implemented in engine/analytics/readiness.py. Until those are wired into
        # this resolver, session count >= 30 acts as the minimum threshold.
        if count >= 30:
            return BotPhase.APPRENTICE
        return BotPhase.STUDENT
