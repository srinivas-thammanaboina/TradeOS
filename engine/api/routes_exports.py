"""Data export API routes for TradeOS Futures."""

import csv
import io
import logging
from datetime import date

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from engine.api.app import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/trades")
async def export_trades_csv(
    request: Request,
    date_from: str = None,
    date_to: str = None,
    user: dict = Depends(get_current_user),
):
    """Export trade-by-trade CSV."""
    db_pool = request.app.state.db_pool
    query = """SELECT p.*, ds.session_date
               FROM positions p
               JOIN daily_sessions ds ON p.session_id = ds.id
               WHERE p.exit_time IS NOT NULL"""
    params = []
    idx = 1

    if date_from:
        query += f" AND ds.session_date >= ${idx}"
        params.append(date.fromisoformat(date_from))
        idx += 1
    if date_to:
        query += f" AND ds.session_date <= ${idx}"
        params.append(date.fromisoformat(date_to))
        idx += 1

    query += " ORDER BY p.entry_time"

    async with db_pool.acquire() as conn:
        rows = await conn.fetch(query, *params)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "date", "instrument", "contract", "side", "qty", "entry_price", "exit_price",
        "realized_pnl", "realized_pnl_ticks", "commission_actual", "exit_reason",
        "playbook_id", "process_grade", "entry_time", "exit_time",
    ])
    for r in rows:
        writer.writerow([
            r.get("session_date"), r.get("instrument_root"), r.get("contract_symbol"),
            r.get("side"), r.get("quantity"), r.get("avg_entry_price"), r.get("avg_exit_price"),
            r.get("realized_pnl"), r.get("realized_pnl_ticks"), r.get("commission_actual"),
            r.get("exit_reason"), r.get("playbook_id"), r.get("process_grade"),
            r.get("entry_time"), r.get("exit_time"),
        ])

    output.seek(0)
    return StreamingResponse(
        output, media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=tradeos_trades.csv"},
    )


@router.get("/sessions")
async def export_sessions(request: Request, limit: int = 90, user: dict = Depends(get_current_user)):
    """Export session summaries."""
    db_pool = request.app.state.db_pool
    async with db_pool.acquire() as conn:
        rows = await conn.fetch(
            """SELECT session_date, phase, session_pnl, session_pnl_ticks,
                      win_count, loss_count, skip_count, halted, regime_tag, trade_mode
               FROM daily_sessions
               WHERE closed_at IS NOT NULL
               ORDER BY session_date DESC LIMIT $1""",
            limit,
        )
    return {"sessions": [dict(r) for r in rows]}


@router.get("/playbook-summary")
async def export_playbook_summary(request: Request, user: dict = Depends(get_current_user)):
    """Export playbook performance summary."""
    db_pool = request.app.state.db_pool
    async with db_pool.acquire() as conn:
        rows = await conn.fetch(
            """SELECT p.playbook_code, p.name,
                      COUNT(pos.id) as total_trades,
                      SUM(CASE WHEN pos.realized_pnl > 0 THEN 1 ELSE 0 END) as wins,
                      SUM(CASE WHEN pos.realized_pnl <= 0 THEN 1 ELSE 0 END) as losses,
                      SUM(pos.realized_pnl) as total_pnl,
                      AVG(pos.realized_pnl_ticks) as avg_pnl_ticks
               FROM playbooks p
               LEFT JOIN positions pos ON pos.playbook_id = p.id AND pos.exit_time IS NOT NULL
               GROUP BY p.id, p.playbook_code, p.name
               ORDER BY p.playbook_code"""
        )
    return {"playbook_summary": [dict(r) for r in rows]}


@router.get("/skip-summary")
async def export_skip_summary(request: Request, user: dict = Depends(get_current_user)):
    """Export skip reason summary."""
    db_pool = request.app.state.db_pool
    async with db_pool.acquire() as conn:
        rows = await conn.fetch(
            """SELECT skip_reason, COUNT(*) as count
               FROM trade_decisions
               WHERE decision_type = 'skip' AND skip_reason IS NOT NULL
               GROUP BY skip_reason ORDER BY count DESC"""
        )
    return {"skip_summary": [dict(r) for r in rows]}
