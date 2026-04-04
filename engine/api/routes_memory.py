"""Memory & rules routes — rules CRUD, pattern library, progress metrics, phase override."""

import json
import logging
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from engine.api.app import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/rules")
async def list_rules(request: Request, status: str = None, user: dict = Depends(get_current_user)):
    db_pool = request.app.state.db_pool
    if status:
        async with db_pool.acquire() as conn:
            rules = await conn.fetch("SELECT * FROM rules WHERE status = $1 ORDER BY created_at DESC", status)
    else:
        async with db_pool.acquire() as conn:
            rules = await conn.fetch("SELECT * FROM rules ORDER BY status, created_at DESC")
    return {"rules": [dict(r) for r in rules]}


@router.post("/rules/{rule_id}/approve")
async def approve_rule(rule_id: int, request: Request, user: dict = Depends(get_current_user)):
    db_pool = request.app.state.db_pool
    async with db_pool.acquire() as conn:
        rule = await conn.fetchrow("SELECT * FROM rules WHERE id = $1", rule_id)
        if not rule:
            raise HTTPException(status_code=404, detail="Rule not found")
        if rule["status"] not in ("hypothesis", "probation"):
            raise HTTPException(status_code=400, detail=f"Cannot approve rule with status '{rule['status']}'")
        new_status = "probation" if rule["status"] == "hypothesis" else "confirmed"
        await conn.execute(
            "UPDATE rules SET status = $1, promoted_at = $2 WHERE id = $3",
            new_status, datetime.now(timezone.utc), rule_id,
        )
        await conn.execute(
            "INSERT INTO rule_events (rule_id, event_type, details) VALUES ($1, 'promoted', $2)",
            rule_id, json.dumps({"from": rule["status"], "to": new_status}),
        )
        await conn.execute(
            """INSERT INTO operator_actions (action_type, target_type, target_id, details, operator)
               VALUES ('approve_rule', 'rule', $1, $2, $3)""",
            rule_id, json.dumps({"from_status": rule["status"], "to_status": new_status}),
            user.get("sub", "trader"),
        )
    return {"rule_id": rule_id, "new_status": new_status}


@router.post("/rules/{rule_id}/reject")
async def reject_rule(rule_id: int, request: Request, user: dict = Depends(get_current_user)):
    db_pool = request.app.state.db_pool
    async with db_pool.acquire() as conn:
        rule = await conn.fetchrow("SELECT * FROM rules WHERE id = $1", rule_id)
        if not rule:
            raise HTTPException(status_code=404, detail="Rule not found")
        if rule["status"] == "hardcoded":
            raise HTTPException(status_code=400, detail="Cannot reject hardcoded rules")
        await conn.execute(
            "UPDATE rules SET status = 'rejected', rejected_at = $1 WHERE id = $2",
            datetime.now(timezone.utc), rule_id,
        )
        await conn.execute(
            "INSERT INTO rule_events (rule_id, event_type, details) VALUES ($1, 'rejected', $2)",
            rule_id, json.dumps({"previous_status": rule["status"]}),
        )
        await conn.execute(
            """INSERT INTO operator_actions (action_type, target_type, target_id, operator)
               VALUES ('reject_rule', 'rule', $1, $2)""",
            rule_id, user.get("sub", "trader"),
        )
    return {"rule_id": rule_id, "status": "rejected"}


@router.get("/memory/sessions")
async def pattern_sessions(
    request: Request, limit: int = 50, offset: int = 0,
    user: dict = Depends(get_current_user),
):
    db_pool = request.app.state.db_pool
    async with db_pool.acquire() as conn:
        sessions = await conn.fetch(
            "SELECT * FROM pattern_sessions ORDER BY session_date DESC LIMIT $1 OFFSET $2",
            limit, offset,
        )
        total = await conn.fetchval("SELECT COUNT(*) FROM pattern_sessions")
    return {"sessions": [dict(s) for s in sessions], "total": total}


@router.get("/memory/retrieved")
async def retrieved_sessions(request: Request, user: dict = Depends(get_current_user)):
    db_pool = request.app.state.db_pool
    settings = request.app.state.settings
    top_n = settings.RETRIEVED_MEMORY_TOP_N
    async with db_pool.acquire() as conn:
        sessions = await conn.fetch(
            "SELECT * FROM pattern_sessions ORDER BY recency_weight DESC, session_date DESC LIMIT $1",
            top_n,
        )
    return {"sessions": [dict(s) for s in sessions]}


@router.get("/progress")
async def bot_progress(request: Request, user: dict = Depends(get_current_user)):
    db_pool = request.app.state.db_pool
    settings = request.app.state.settings
    async with db_pool.acquire() as conn:
        total_sessions = await conn.fetchval(
            "SELECT COUNT(*) FROM daily_sessions WHERE closed_at IS NOT NULL"
        ) or 0
        phase = settings.BOT_PHASE
        override = await conn.fetchrow(
            "SELECT details FROM operator_actions WHERE action_type = 'phase_override' ORDER BY created_at DESC LIMIT 1"
        )
        if override and override["details"]:
            phase = override["details"].get("phase", phase)
        elif total_sessions >= 30:
            phase = "apprentice"

        accuracy_trend = await conn.fetch(
            """SELECT session_date, plan_accuracy_score FROM pattern_sessions
               WHERE plan_accuracy_score IS NOT NULL ORDER BY session_date DESC LIMIT 10"""
        )
        total_positions = await conn.fetchval("SELECT COUNT(*) FROM positions WHERE exit_time IS NOT NULL") or 0
        winning_positions = await conn.fetchval(
            "SELECT COUNT(*) FROM positions WHERE exit_time IS NOT NULL AND realized_pnl > 0"
        ) or 0
        win_rate = winning_positions / total_positions if total_positions > 0 else 0

        weekly_pnl = await conn.fetch(
            """SELECT date_trunc('week', session_date) as week, SUM(session_pnl) as weekly_pnl
               FROM daily_sessions WHERE session_date >= CURRENT_DATE - INTERVAL '8 weeks'
               GROUP BY week ORDER BY week DESC"""
        )
        transitions = await conn.fetch(
            "SELECT * FROM operator_actions WHERE action_type = 'phase_override' ORDER BY created_at DESC LIMIT 10"
        )

    return {
        "phase": phase,
        "total_sessions": total_sessions,
        "sessions_to_apprentice": max(0, 30 - total_sessions),
        "win_rate": round(win_rate, 4),
        "total_trades": total_positions,
        "accuracy_trend": [dict(a) for a in accuracy_trend],
        "weekly_pnl": [dict(w) for w in weekly_pnl],
        "phase_transitions": [dict(t) for t in transitions],
        "trading_domain": "futures",
    }


class PhaseOverrideRequest(BaseModel):
    phase: str


@router.post("/settings/phase")
async def override_phase(body: PhaseOverrideRequest, request: Request, user: dict = Depends(get_current_user)):
    db_pool = request.app.state.db_pool
    valid_overrides = {"autonomous"}
    if body.phase.lower() not in valid_overrides:
        raise HTTPException(
            status_code=400,
            detail="Only 'autonomous' can be set via override. Student/Apprentice are derived automatically.",
        )
    async with db_pool.acquire() as conn:
        await conn.execute(
            """INSERT INTO operator_actions (action_type, target_type, details, operator)
               VALUES ('phase_override', 'phase', $1, $2)""",
            json.dumps({"phase": body.phase.lower()}),
            user.get("sub", "trader"),
        )
    return {"phase": body.phase.lower(), "status": "override_applied"}
