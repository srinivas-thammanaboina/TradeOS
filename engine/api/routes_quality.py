"""Execution quality + bot health API routes."""

import logging
from datetime import date

from fastapi import APIRouter, Depends, Request

from engine.api.app import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter()


# ── Execution Quality ───────────────────────────────────────

@router.get("/quality/today")
async def get_today_quality(request: Request, user: dict = Depends(get_current_user)):
    """Get today's execution quality records."""
    db_pool = request.app.state.db_pool
    today = date.today()

    async with db_pool.acquire() as conn:
        session = await conn.fetchrow(
            "SELECT id FROM daily_sessions WHERE session_date = $1", today
        )
        if not session:
            return {"records": [], "summary": None}

        records = await conn.fetch(
            """SELECT * FROM execution_quality
               WHERE session_id = $1 ORDER BY created_at DESC""",
            session["id"],
        )

        # Grade summary
        grade_counts = {}
        total_slippage = 0
        total_latency = 0
        count = 0
        for r in records:
            g = r.get("quality_grade", "unknown")
            grade_counts[g] = grade_counts.get(g, 0) + 1
            if r.get("slippage_ticks") is not None:
                total_slippage += r["slippage_ticks"]
                count += 1
            if r.get("fill_latency_ms") is not None:
                total_latency += r["fill_latency_ms"]

    return {
        "records": [dict(r) for r in records],
        "summary": {
            "total_fills": len(records),
            "grade_breakdown": grade_counts,
            "avg_slippage_ticks": round(total_slippage / count, 2) if count > 0 else 0,
            "avg_latency_ms": round(total_latency / count, 0) if count > 0 else 0,
        },
    }


@router.get("/quality/rolling")
async def get_rolling_quality(request: Request, user: dict = Depends(get_current_user)):
    """Get rolling window quality metrics from the live service."""
    quality_svc = getattr(request.app.state, "quality_service", None)
    if not quality_svc:
        return {"available": False}

    return {
        "available": True,
        "avg_slippage_ticks": round(quality_svc.avg_slippage_ticks, 2),
        "avg_fill_latency_ms": round(quality_svc.avg_fill_latency_ms, 0),
        "poor_fill_rate": round(quality_svc.poor_fill_rate, 3),
        "reject_rate": round(quality_svc.reject_rate, 3),
        "recent_grades": quality_svc.recent_grades,
    }


# ── Bot Health ──────────────────────────────────────────────

@router.get("/health/current")
async def get_health_current(request: Request, user: dict = Depends(get_current_user)):
    """Get current bot health score and status."""
    governor = getattr(request.app.state, "health_governor", None)
    if not governor:
        return {"available": False}

    score = governor.compute_health()
    return {
        "available": True,
        "penalty_points": score.penalty_points,
        "tier": score.tier,
        "recommended_action": score.recommended_action,
        "active_penalties": score.active_penalties,
        "is_healthy": governor.is_healthy,
    }


@router.get("/health/anomalies")
async def get_anomalies(
    request: Request,
    limit: int = 50,
    resolved: bool = False,
    user: dict = Depends(get_current_user),
):
    """Get anomaly events."""
    db_pool = request.app.state.db_pool
    if resolved:
        query = "SELECT * FROM anomaly_events ORDER BY created_at DESC LIMIT $1"
    else:
        query = "SELECT * FROM anomaly_events WHERE resolved = FALSE ORDER BY created_at DESC LIMIT $1"

    async with db_pool.acquire() as conn:
        rows = await conn.fetch(query, limit)

    return {"anomalies": [dict(r) for r in rows]}


@router.get("/quality/governor")
async def get_quality_governor_status(request: Request, user: dict = Depends(get_current_user)):
    """Get execution quality governor status."""
    gov = getattr(request.app.state, "quality_governor", None)
    if not gov:
        return {"available": False}

    return {
        "available": True,
        "system_halted": gov.is_system_halted,
        "halted_instruments": list(gov.halted_instruments),
    }
