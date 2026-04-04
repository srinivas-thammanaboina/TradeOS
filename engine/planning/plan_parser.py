"""
Plan parser for TradeOS Futures — converts trader text/image input to structured plan.
Uses Claude AI (only outside market hours).
"""

import logging

from engine.domain.ai_policy import check_ai_blackout
from engine.domain.schemas import PremarketPlanSchema

logger = logging.getLogger(__name__)


class PlanParseError(Exception):
    pass


class PlanParser:
    """Parses trader plan input into PremarketPlanSchema using Claude."""

    def __init__(self, settings):
        self.settings = settings

    async def parse_trader_plan(
        self,
        text_input: str,
        session_date,
        phase,
        chart_image_base64=None,
    ) -> PremarketPlanSchema:
        """Parse trader text plan into structured schema. Uses Claude API."""
        check_ai_blackout(self.settings)
        # TODO: Implement Claude-based plan parsing for futures
        raise PlanParseError("Plan parser not yet implemented for futures")
