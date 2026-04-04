"""Risk budget API routes — budget status, allocations, skip metrics."""

import logging
from datetime import date

from fastapi import APIRouter, Depends, Request

from engine.api.app import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/budget/today")
async def get_today_budget(request: Request, user: dict = Depends(get_current_user)):
    """Get today's risk budget status."""
    db_pool = request.app.state.db_pool
    today = date.today()

    async with db_pool.acquire() as conn:
        session = await conn.fetchrow(
            "SELECT id FROM daily_sessions WHERE session_date = $1", today
        )
        if not session:
            return {"budget": None}

        budget = await conn.fetchrow(
            """SELECT * FROM risk_budgets
               WHERE session_id = $1 ORDER BY computed_at DESC LIMIT 1""",
            session["id"],
        )

    return {"budget": dict(budget) if budget else None}


@router.get("/allocations/today")
async def get_today_allocations(request: Request, user: dict = Depends(get_current_user)):
    """Get today's trade-level allocation decisions."""
    db_pool = request.app.state.db_pool
    today = date.today()

    async with db_pool.acquire() as conn:
        session = await conn.fetchrow(
            "SELECT id FROM daily_sessions WHERE session_date = $1", today
        )
        if not session:
            return {"allocations": []}

        allocations = await conn.fetch(
            """SELECT ra.*, p.playbook_code
               FROM risk_allocations ra
               LEFT JOIN playbooks p ON ra.playbook_id = p.id
               WHERE ra.session_id = $1
               ORDER BY ra.created_at DESC""",
            session["id"],
        )

    return {"allocations": [dict(a) for a in allocations]}


@router.get("/skips/today")
async def get_today_skips(request: Request, user: dict = Depends(get_current_user)):
    """Get today's skip decisions with reason breakdown."""
    db_pool = request.app.state.db_pool
    today = date.today()

    async with db_pool.acquire() as conn:
        session = await conn.fetchrow(
            "SELECT id, skip_count, win_count, loss_count FROM daily_sessions WHERE session_date = $1",
            today,
        )
        if not session:
            return {"skips": [], "summary": None}

        skips = await conn.fetch(
            """SELECT setup_id, instrument_root, skip_reason, rationale, created_at
               FROM trade_decisions
               WHERE session_id = $1 AND decision_type = 'skip'
               ORDER BY created_at DESC""",
            session["id"],
        )

        # Reason breakdown
        reason_counts = {}
        for s in skips:
            r = s["skip_reason"] or "unknown"
            reason_counts[r] = reason_counts.get(r, 0) + 1

    return {
        "skips": [dict(s) for s in skips],
        "summary": {
            "total_skips": session["skip_count"] or len(skips),
            "trades": session["win_count"] + session["loss_count"],
            "by_reason": reason_counts,
            "no_trade_day": (session["win_count"] + session["loss_count"]) == 0 and len(skips) > 0,
        },
    }


@router.get("/summary/today")
async def get_today_risk_summary(request: Request, user: dict = Depends(get_current_user)):
    """Combined risk summary: budget + allocations + skips."""
    db_pool = request.app.state.db_pool
    today = date.today()

    async with db_pool.acquire() as conn:
        session = await conn.fetchrow(
            "SELECT * FROM daily_sessions WHERE session_date = $1", today
        )
        if not session:
            return {"session": None}

        budget = await conn.fetchrow(
            "SELECT * FROM risk_budgets WHERE session_id = $1 ORDER BY computed_at DESC LIMIT 1",
            session["id"],
        )
        alloc_count = await conn.fetchval(
            "SELECT COUNT(*) FROM risk_allocations WHERE session_id = $1",
            session["id"],
        )
        skip_count = await conn.fetchval(
            "SELECT COUNT(*) FROM trade_decisions WHERE session_id = $1 AND decision_type = 'skip'",
            session["id"],
        )

    return {
        "session_pnl": float(session["session_pnl"]) if session["session_pnl"] else 0,
        "halted": session["halted"],
        "budget": dict(budget) if budget else None,
        "allocation_count": alloc_count or 0,
        "skip_count": skip_count or 0,
        "win_count": session["win_count"],
        "loss_count": session["loss_count"],
        "trade_mode": session.get("trade_mode"),
    }
