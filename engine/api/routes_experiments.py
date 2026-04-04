"""Experiment and phase readiness API routes."""

import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from typing import Optional

from engine.api.app import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter()


class CreateExperimentRequest(BaseModel):
    code: str
    title: str
    hypothesis: str
    target_metric: str
    playbook_code: Optional[str] = None
    success_criteria: Optional[str] = None
    stop_criteria: Optional[str] = None


@router.get("/")
async def list_experiments(
    request: Request, status: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    """List experiments, optionally filtered by status."""
    db_pool = request.app.state.db_pool
    if status:
        async with db_pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM experiments WHERE status = $1 ORDER BY created_at DESC", status
            )
    else:
        async with db_pool.acquire() as conn:
            rows = await conn.fetch("SELECT * FROM experiments ORDER BY created_at DESC")
    return {"experiments": [dict(r) for r in rows]}


@router.post("/")
async def create_experiment(
    body: CreateExperimentRequest, request: Request,
    user: dict = Depends(get_current_user),
):
    """Create a new experiment."""
    db_pool = request.app.state.db_pool
    playbook_id = None
    if body.playbook_code:
        async with db_pool.acquire() as conn:
            pb = await conn.fetchrow(
                "SELECT id FROM playbooks WHERE playbook_code = $1", body.playbook_code
            )
            if pb:
                playbook_id = pb["id"]

    async with db_pool.acquire() as conn:
        row = await conn.fetchrow(
            """INSERT INTO experiments
               (experiment_code, title, hypothesis, target_metric,
                linked_playbook_id, success_criteria, stop_criteria)
               VALUES ($1,$2,$3,$4,$5,$6,$7) RETURNING id""",
            body.code, body.title, body.hypothesis, body.target_metric,
            playbook_id, body.success_criteria, body.stop_criteria,
        )
        await conn.execute(
            """INSERT INTO operator_actions (action_type, target_type, target_id, details, operator)
               VALUES ('create_experiment', 'experiment', $1, $2, $3)""",
            row["id"], json.dumps({"code": body.code}), user.get("sub", "trader"),
        )
    return {"experiment_id": row["id"], "code": body.code, "status": "proposed"}


@router.post("/{experiment_id}/pause")
async def pause_experiment(experiment_id: int, request: Request, user: dict = Depends(get_current_user)):
    db_pool = request.app.state.db_pool
    async with db_pool.acquire() as conn:
        await conn.execute("UPDATE experiments SET status = 'paused' WHERE id = $1", experiment_id)
        await conn.execute(
            """INSERT INTO operator_actions (action_type, target_type, target_id, operator)
               VALUES ('pause_experiment', 'experiment', $1, $2)""",
            experiment_id, user.get("sub", "trader"),
        )
    return {"experiment_id": experiment_id, "status": "paused"}


@router.post("/{experiment_id}/resume")
async def resume_experiment(experiment_id: int, request: Request, user: dict = Depends(get_current_user)):
    db_pool = request.app.state.db_pool
    async with db_pool.acquire() as conn:
        await conn.execute("UPDATE experiments SET status = 'running' WHERE id = $1", experiment_id)
        await conn.execute(
            """INSERT INTO operator_actions (action_type, target_type, target_id, operator)
               VALUES ('resume_experiment', 'experiment', $1, $2)""",
            experiment_id, user.get("sub", "trader"),
        )
    return {"experiment_id": experiment_id, "status": "running"}


@router.get("/readiness")
async def get_readiness(request: Request, user: dict = Depends(get_current_user)):
    """Get phase readiness scores."""
    db_pool = request.app.state.db_pool
    async with db_pool.acquire() as conn:
        scores = await conn.fetch(
            "SELECT * FROM phase_readiness_scores ORDER BY computed_at DESC LIMIT 10"
        )
    return {"scores": [dict(s) for s in scores]}
