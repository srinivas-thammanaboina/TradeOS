"""
Converts approved plan into execution-ready form for the futures engine.
"""

import logging
from dataclasses import dataclass, field
from typing import Optional

from engine.domain.schemas import PremarketPlanSchema, TradeSetupSchema

logger = logging.getLogger(__name__)


@dataclass
class ExecutableSetup:
    id: str
    instrument_root: str
    playbook_code: Optional[str]
    side: str
    trigger_level: float
    trigger_condition: str
    confirmation_timeframe_min: int
    stop_ticks: int
    target_ticks: int
    base_qty: int
    sizing_modifier: float
    exit_levels: list = field(default_factory=list)
    time_stop_minutes: Optional[int] = None
    trail_after_partial: bool = False
    notes: Optional[str] = None
    filled: bool = False
    priority: int = 1


@dataclass
class ExecutablePlan:
    plan_id: int
    setups: tuple[ExecutableSetup, ...]


class ExecutablePlanBuilder:
    """Builds ExecutablePlan from PremarketPlanSchema."""

    def build(self, schema: PremarketPlanSchema, plan_id: int) -> ExecutablePlan:
        setups = []
        for s in sorted(schema.trade_setups, key=lambda x: x.priority):
            setup = ExecutableSetup(
                id=s.id,
                instrument_root=s.instrument_root,
                playbook_code=s.playbook_code,
                side=s.side,
                trigger_level=s.trigger.level,
                trigger_condition=s.trigger.condition,
                confirmation_timeframe_min=s.trigger.confirmation_timeframe_min,
                stop_ticks=s.exit.stop_ticks,
                target_ticks=s.exit.target_ticks,
                base_qty=s.sizing.base_qty,
                sizing_modifier=s.sizing.sizing_modifier,
                exit_levels=[lv.model_dump() for lv in (s.exit.exit_levels or [])],
                time_stop_minutes=s.exit.time_stop_minutes,
                trail_after_partial=s.exit.trail_after_partial,
                notes=s.notes,
                priority=s.priority,
            )
            setups.append(setup)

        logger.info("Built executable plan: %d setups from plan_id=%d", len(setups), plan_id)
        return ExecutablePlan(plan_id=plan_id, setups=tuple(setups))
