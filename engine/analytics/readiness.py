"""
Phase readiness scoring for TradeOS.
Autonomy is earned by competence, not time.
"""

import logging
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class ReadinessScore:
    plan_accuracy: float = 0.0
    execution_reliability: float = 0.0
    risk_discipline: float = 0.0
    slippage_stability: float = 0.0
    system_health: float = 0.0
    overall: float = 0.0
    recommendation: str = "stay"  # "stay" | "promote" | "demote"


class ReadinessScorer:
    """Computes phase readiness scores from session history."""

    def __init__(self, db_pool):
        self.db_pool = db_pool

    async def compute(self, session_id: int, phase_candidate: str) -> ReadinessScore:
        """Compute readiness score for potential phase transition."""
        # TODO: Implement real scoring from historical data
        return ReadinessScore(recommendation="stay")
