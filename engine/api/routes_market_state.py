"""Market state API routes — current state, history, eligibility."""

import logging
from datetime import date

from fastapi import APIRouter, Depends, Request

from engine.api.app import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/current")
async def get_current_state(request: Request, user: dict = Depends(get_current_user)):
    """Get the latest market state decision."""
    svc = getattr(request.app.state, "market_state_service", None)

    if not svc or not svc.latest_decision:
        return {
            "regime": None,
            "trade_mode": None,
            "confidence": None,
            "reason_codes": [],
            "snapshot_id": None,
            "message": "No market state computed yet",
        }

    decision = svc.latest_decision
    calendar = getattr(request.app.state, "session_calendar", None)
    session_tag = calendar.get_current_session_tag() if calendar else None
    session_mode = calendar.get_session_mode() if calendar else None

    return {
        "regime": decision.regime,
        "trade_mode": decision.trade_mode,
        "confidence": decision.confidence,
        "reason_codes": decision.reason_codes,
        "snapshot_id": svc.latest_snapshot_id,
        "session_tag": session_tag,
        "session_mode": session_mode,
        "trading_allowed": svc.is_trading_allowed(),
        "blocked": svc.is_blocked(),
    }


@router.get("/history")
async def get_state_history(
    request: Request,
    limit: int = 50,
    offset: int = 0,
    user: dict = Depends(get_current_user),
):
    """Get market state snapshot history."""
    db_pool = request.app.state.db_pool
    today = date.today()

    async with db_pool.acquire() as conn:
        snapshots = await conn.fetch(
            """SELECT id, session_id, snapshot_time, regime, confidence,
                      trade_mode, reason_codes, features_json
               FROM market_state_snapshots
               ORDER BY snapshot_time DESC
               LIMIT $1 OFFSET $2""",
            limit, offset,
        )
        total = await conn.fetchval("SELECT COUNT(*) FROM market_state_snapshots")

    return {"snapshots": [dict(s) for s in snapshots], "total": total}


@router.get("/history/today")
async def get_today_state_history(request: Request, user: dict = Depends(get_current_user)):
    """Get all market state snapshots for today."""
    db_pool = request.app.state.db_pool
    today = date.today()

    async with db_pool.acquire() as conn:
        session = await conn.fetchrow(
            "SELECT id FROM daily_sessions WHERE session_date = $1", today
        )
        if not session:
            return {"snapshots": []}

        snapshots = await conn.fetch(
            """SELECT id, snapshot_time, regime, confidence, trade_mode, reason_codes
               FROM market_state_snapshots
               WHERE session_id = $1
               ORDER BY snapshot_time""",
            session["id"],
        )

    return {"snapshots": [dict(s) for s in snapshots]}


@router.get("/eligibility")
async def get_playbook_eligibility(request: Request, user: dict = Depends(get_current_user)):
    """Get current playbook eligibility based on market state."""
    svc = getattr(request.app.state, "market_state_service", None)
    resolver = getattr(request.app.state, "playbook_resolver", None)
    health = getattr(request.app.state, "health_governor", None)

    if not svc or not svc.latest_decision or not resolver:
        return {"eligible": [], "suppressed": [], "message": "Market state not ready"}

    current_regime = svc.current_regime
    bot_healthy = health.is_healthy if health else True

    result = resolver.resolve(
        current_regime=current_regime,
        bot_health_ok=bot_healthy,
    )

    return {
        "regime": current_regime,
        "trade_mode": svc.current_trade_mode,
        **result,
    }


@router.get("/session-windows")
async def get_session_windows(request: Request, user: dict = Depends(get_current_user)):
    """Get session window configuration and current window."""
    calendar = getattr(request.app.state, "session_calendar", None)
    if not calendar:
        return {"current_window": None, "windows": []}

    schedule = await calendar.get_session_schedule(date.today())
    current_tag = calendar.get_current_session_tag()
    current_mode = calendar.get_session_mode()

    return {
        "current_window": current_tag,
        "current_mode": current_mode,
        **schedule,
    }
