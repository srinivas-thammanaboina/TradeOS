"""Trade routes — positions, decisions, journal, session summary."""

import logging
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request

from engine.api.app import get_current_user
from engine.domain.trading_date import trading_date_today

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/positions/today")
async def positions_today(request: Request, user: dict = Depends(get_current_user)):
    db_pool = request.app.state.db_pool
    today = trading_date_today()
    async with db_pool.acquire() as conn:
        session = await conn.fetchrow(
            "SELECT id FROM daily_sessions WHERE session_date = $1", today
        )
        if not session:
            return {"positions": []}
        positions = await conn.fetch(
            "SELECT * FROM positions WHERE session_id = $1 ORDER BY entry_time",
            session["id"],
        )
    return {"positions": [dict(p) for p in positions]}


@router.get("/positions/{position_id}")
async def position_detail(position_id: int, request: Request, user: dict = Depends(get_current_user)):
    db_pool = request.app.state.db_pool
    async with db_pool.acquire() as conn:
        position = await conn.fetchrow("SELECT * FROM positions WHERE id = $1", position_id)
        if not position:
            raise HTTPException(status_code=404, detail="Position not found")
        orders = await conn.fetch(
            "SELECT * FROM orders WHERE id = $1 OR id = $2 ORDER BY created_at",
            position["entry_order_id"], position["exit_order_id"],
        )
        decisions = await conn.fetch(
            "SELECT * FROM trade_decisions WHERE session_id = $1 AND contract_symbol = $2 ORDER BY created_at",
            position["session_id"], position["contract_symbol"],
        )
        brackets = await conn.fetch(
            "SELECT * FROM bracket_groups WHERE position_id = $1",
            position_id,
        )
    return {
        "position": dict(position),
        "orders": [dict(o) for o in orders],
        "decisions": [dict(d) for d in decisions],
        "brackets": [dict(b) for b in brackets],
    }


@router.get("/decisions/today")
async def decisions_today(request: Request, user: dict = Depends(get_current_user)):
    db_pool = request.app.state.db_pool
    today = trading_date_today()
    async with db_pool.acquire() as conn:
        session = await conn.fetchrow(
            "SELECT id FROM daily_sessions WHERE session_date = $1", today
        )
        if not session:
            return {"decisions": []}
        decisions = await conn.fetch(
            "SELECT * FROM trade_decisions WHERE session_id = $1 ORDER BY created_at",
            session["id"],
        )
    return {"decisions": [dict(d) for d in decisions]}


@router.get("/journal")
async def trade_journal(
    request: Request,
    limit: int = 50,
    offset: int = 0,
    instrument: Optional[str] = None,
    playbook_id: Optional[int] = None,
    grade: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    db_pool = request.app.state.db_pool
    query = """SELECT p.*, ds.session_date
               FROM positions p
               JOIN daily_sessions ds ON p.session_id = ds.id
               WHERE 1=1"""
    params = []
    idx = 1

    if instrument:
        query += f" AND p.instrument_root = ${idx}"
        params.append(instrument)
        idx += 1
    if playbook_id:
        query += f" AND p.playbook_id = ${idx}"
        params.append(playbook_id)
        idx += 1
    if grade:
        query += f" AND p.process_grade = ${idx}"
        params.append(grade)
        idx += 1
    if date_from:
        query += f" AND ds.session_date >= ${idx}"
        params.append(date.fromisoformat(date_from))
        idx += 1
    if date_to:
        query += f" AND ds.session_date <= ${idx}"
        params.append(date.fromisoformat(date_to))
        idx += 1

    count_query = query.replace("SELECT p.*, ds.session_date", "SELECT COUNT(*)")
    query += f" ORDER BY p.entry_time DESC LIMIT ${idx} OFFSET ${idx+1}"
    params.extend([limit, offset])

    async with db_pool.acquire() as conn:
        positions = await conn.fetch(query, *params)
        total = await conn.fetchval(count_query, *params[:-2])
    return {"positions": [dict(p) for p in positions], "total": total}


@router.get("/session/today")
async def session_today(request: Request, user: dict = Depends(get_current_user)):
    db_pool = request.app.state.db_pool
    today = trading_date_today()
    async with db_pool.acquire() as conn:
        session = await conn.fetchrow(
            "SELECT * FROM daily_sessions WHERE session_date = $1", today
        )
    if not session:
        return {"session": None}
    return {"session": dict(session)}
