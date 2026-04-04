"""Playbook API routes — list, detail, stats, eligibility history."""

import logging
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request

from engine.api.app import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/")
async def list_playbooks(request: Request, user: dict = Depends(get_current_user)):
    """List all playbooks with status."""
    db_pool = request.app.state.db_pool
    async with db_pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT * FROM playbooks ORDER BY playbook_code"
        )
    return {"playbooks": [dict(r) for r in rows]}


@router.get("/{code}")
async def get_playbook(code: str, request: Request, user: dict = Depends(get_current_user)):
    """Get a single playbook by code with version history."""
    registry = getattr(request.app.state, "playbook_registry", None)
    if not registry:
        raise HTTPException(status_code=500, detail="Playbook registry not available")

    pb = registry.get(code)
    if not pb:
        raise HTTPException(status_code=404, detail=f"Playbook not found: {code}")

    versions = await registry.get_version_history(code)
    stats = await registry.get_daily_stats(code, limit=30)

    return {
        "playbook": pb,
        "versions": versions,
        "daily_stats": stats,
    }


@router.get("/{code}/stats")
async def get_playbook_stats(
    code: str, request: Request, limit: int = 30,
    user: dict = Depends(get_current_user),
):
    """Get daily stats for a playbook."""
    registry = getattr(request.app.state, "playbook_registry", None)
    if not registry:
        raise HTTPException(status_code=500, detail="Playbook registry not available")

    stats = await registry.get_daily_stats(code, limit=limit)
    return {"playbook_code": code, "daily_stats": stats}


@router.get("/eligibility/today")
async def get_today_eligibility(request: Request, user: dict = Depends(get_current_user)):
    """Get today's playbook eligibility events."""
    db_pool = request.app.state.db_pool
    today = date.today()

    async with db_pool.acquire() as conn:
        session = await conn.fetchrow(
            "SELECT id FROM daily_sessions WHERE session_date = $1", today
        )
        if not session:
            return {"events": []}

        events = await conn.fetch(
            """SELECT pe.*, p.playbook_code, p.name as playbook_name
               FROM playbook_eligibility_events pe
               JOIN playbooks p ON pe.playbook_id = p.id
               WHERE pe.session_id = $1
               ORDER BY pe.created_at DESC""",
            session["id"],
        )

    return {"events": [dict(e) for e in events]}


@router.get("/export/yaml")
async def export_playbooks_yaml(request: Request, user: dict = Depends(get_current_user)):
    """Export current playbooks as YAML for version control."""
    registry = getattr(request.app.state, "playbook_registry", None)
    if not registry:
        raise HTTPException(status_code=500, detail="Playbook registry not available")

    yaml_content = await registry.export_to_yaml()
    return {"yaml": yaml_content}
