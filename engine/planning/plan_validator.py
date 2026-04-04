"""
Plan validation and approval orchestration for TradeOS Futures.
"""

import logging
from dataclasses import dataclass
from datetime import date
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class ApprovalResult:
    approved: bool
    reason: str


class PlanValidator:
    """Validates plan schema and preconditions."""

    def __init__(self, settings, db_pool):
        self.settings = settings
        self.db_pool = db_pool

    async def validate(self, plan_json: dict) -> list[str]:
        """Validate plan and return list of errors (empty = valid)."""
        errors = []
        setups = plan_json.get("trade_setups", [])
        if not setups:
            errors.append("No trade setups defined")

        for setup in setups:
            if not setup.get("instrument_root"):
                errors.append(f"Setup {setup.get('id', '?')} missing instrument_root")
            if not setup.get("exit", {}).get("stop_ticks"):
                errors.append(f"Setup {setup.get('id', '?')} missing stop_ticks")

        return errors


class ApprovalOrchestrator:
    """Orchestrates the plan approval flow."""

    def __init__(self, settings, validator: PlanValidator, db_pool):
        self.settings = settings
        self.validator = validator
        self.db_pool = db_pool

    async def run_approval_flow(self, session_date: date) -> ApprovalResult:
        """Run precondition checks for today's plan."""
        async with self.db_pool.acquire() as conn:
            plan = await conn.fetchrow(
                "SELECT id, plan_json, status FROM plans WHERE session_date = $1 ORDER BY version DESC LIMIT 1",
                session_date,
            )
        if not plan:
            return ApprovalResult(False, "no_plan_found")
        if plan["status"] == "approved":
            return ApprovalResult(True, "already_approved")

        errors = await self.validator.validate(plan["plan_json"])
        if errors:
            return ApprovalResult(False, f"validation_errors: {errors}")

        return ApprovalResult(True, "preconditions_passed")

    async def check_silence_deadline(self, plan_id: int) -> ApprovalResult:
        """Auto-approve on silence deadline if preconditions pass."""
        # TODO: Implement silence-deadline logic
        return ApprovalResult(False, "silence_deadline_not_implemented")
