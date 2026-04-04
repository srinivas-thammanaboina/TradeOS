"""Plan routes — upload, approve, reject, feedback, preconditions, history."""

import asyncio
import json
import logging
from datetime import date, datetime

import pytz
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel
from typing import Optional

from engine.api.app import get_current_user
from engine.domain.trading_date import trading_date_today

logger = logging.getLogger(__name__)

router = APIRouter()


class PlanUploadRequest(BaseModel):
    text_input: str
    chart_image_base64: Optional[str] = None


class PlanFeedbackRequest(BaseModel):
    feedback: str


@router.post("/upload")
async def upload_plan(
    body: PlanUploadRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    user: dict = Depends(get_current_user),
):
    """Upload text plan + optional chart. Triggers PlanParser as background task."""
    settings = request.app.state.settings
    db_pool = request.app.state.db_pool
    today = trading_date_today()

    current_phase = settings.BOT_PHASE.lower()
    async with db_pool.acquire() as conn:
        row = await conn.fetchrow(
            """INSERT INTO plans (session_date, status, generated_by, plan_json, phase)
               VALUES ($1, 'draft', 'trader', $2, $3)
               RETURNING id""",
            today,
            json.dumps({"raw_text": body.text_input, "has_chart": body.chart_image_base64 is not None}),
            current_phase,
        )
    plan_id = row["id"]

    async with db_pool.acquire() as conn:
        await conn.execute(
            """INSERT INTO operator_actions (action_type, target_type, target_id, details, operator)
               VALUES ('plan_upload', 'plan', $1, $2, $3)""",
            plan_id, json.dumps({"text_length": len(body.text_input)}), user.get("sub", "trader"),
        )

    async def run_parse():
        from engine.planning.plan_parser import PlanParser, PlanParseError
        from engine.domain.enums import BotPhase
        parser = PlanParser(settings)
        try:
            phase = BotPhase(settings.BOT_PHASE.lower())
            plan = await parser.parse_trader_plan(
                text_input=body.text_input,
                chart_image_base64=body.chart_image_base64,
                session_date=today,
                phase=phase,
            )
            async with db_pool.acquire() as conn:
                await conn.execute(
                    "UPDATE plans SET plan_json = $1, status = 'pending_approval', phase = $2 WHERE id = $3",
                    plan.model_dump(mode="json"), phase.value, plan_id,
                )
        except PlanParseError as e:
            logger.error("Plan parsing failed for plan %d: %s", plan_id, e)
            async with db_pool.acquire() as conn:
                await conn.execute(
                    "UPDATE plans SET status = 'expired' WHERE id = $1", plan_id,
                )
        except Exception as e:
            logger.error("Unexpected error parsing plan %d: %s", plan_id, e)
            async with db_pool.acquire() as conn:
                await conn.execute(
                    "UPDATE plans SET status = 'expired' WHERE id = $1", plan_id,
                )

    background_tasks.add_task(run_parse)
    return {"plan_id": plan_id, "status": "draft", "message": "Plan uploaded, parsing initiated"}


@router.get("/today")
async def get_today_plan(request: Request, user: dict = Depends(get_current_user)):
    db_pool = request.app.state.db_pool
    today = trading_date_today()
    async with db_pool.acquire() as conn:
        plan = await conn.fetchrow(
            """SELECT id, session_date, version, status, generated_by, plan_json, feedback,
                      created_at, approved_at, rejected_at
               FROM plans WHERE session_date = $1
               ORDER BY version DESC LIMIT 1""",
            today,
        )
    if not plan:
        raise HTTPException(status_code=404, detail="No plan found for today")
    return dict(plan)


@router.post("/approve")
async def approve_plan(request: Request, user: dict = Depends(get_current_user)):
    settings = request.app.state.settings
    db_pool = request.app.state.db_pool
    tz = pytz.timezone(settings.TIMEZONE)
    now = datetime.now(tz).time()
    if now >= settings.PLAN_APPROVAL_DEADLINE:
        raise HTTPException(status_code=400, detail="Approval deadline passed")

    today = trading_date_today()
    async with db_pool.acquire() as conn:
        plan = await conn.fetchrow(
            "SELECT id, status FROM plans WHERE session_date = $1 ORDER BY version DESC LIMIT 1",
            today,
        )
        if not plan:
            raise HTTPException(status_code=404, detail="No plan found for today")
        if plan["status"] == "approved":
            return {"plan_id": plan["id"], "status": "already_approved"}
        await conn.execute(
            "UPDATE plans SET status = 'approved', approved_at = NOW() WHERE id = $1",
            plan["id"],
        )
        await conn.execute(
            """INSERT INTO operator_actions (action_type, target_type, target_id, operator)
               VALUES ('approve_plan', 'plan', $1, $2)""",
            plan["id"], user.get("sub", "trader"),
        )
    return {"plan_id": plan["id"], "status": "approved"}


@router.post("/reject")
async def reject_plan(request: Request, user: dict = Depends(get_current_user)):
    db_pool = request.app.state.db_pool
    today = trading_date_today()
    async with db_pool.acquire() as conn:
        plan = await conn.fetchrow(
            "SELECT id FROM plans WHERE session_date = $1 ORDER BY version DESC LIMIT 1",
            today,
        )
        if not plan:
            raise HTTPException(status_code=404, detail="No plan found for today")
        await conn.execute(
            "UPDATE plans SET status = 'rejected', rejected_at = NOW() WHERE id = $1",
            plan["id"],
        )
        await conn.execute(
            """INSERT INTO operator_actions (action_type, target_type, target_id, operator)
               VALUES ('reject_plan', 'plan', $1, $2)""",
            plan["id"], user.get("sub", "trader"),
        )
    return {"plan_id": plan["id"], "status": "rejected"}


@router.post("/feedback")
async def add_feedback(body: PlanFeedbackRequest, request: Request, user: dict = Depends(get_current_user)):
    db_pool = request.app.state.db_pool
    today = trading_date_today()
    async with db_pool.acquire() as conn:
        plan = await conn.fetchrow(
            "SELECT id FROM plans WHERE session_date = $1 ORDER BY version DESC LIMIT 1",
            today,
        )
        if not plan:
            raise HTTPException(status_code=404, detail="No plan found for today")
        await conn.execute("UPDATE plans SET feedback = $1 WHERE id = $2", body.feedback, plan["id"])
    return {"plan_id": plan["id"], "feedback_added": True}


@router.get("/preconditions")
async def get_preconditions(request: Request, user: dict = Depends(get_current_user)):
    db_pool = request.app.state.db_pool
    today = trading_date_today()
    async with db_pool.acquire() as conn:
        plan = await conn.fetchrow(
            "SELECT id FROM plans WHERE session_date = $1 ORDER BY version DESC LIMIT 1",
            today,
        )
        if not plan:
            return {"plan_id": None, "events": []}
        events = await conn.fetch(
            """SELECT event_type, result, details, created_at
               FROM plan_approval_events
               WHERE plan_id = $1 ORDER BY created_at""",
            plan["id"],
        )
    return {"plan_id": plan["id"], "events": [dict(e) for e in events]}


@router.get("/history")
async def plan_history(
    request: Request,
    limit: int = 20,
    offset: int = 0,
    user: dict = Depends(get_current_user),
):
    db_pool = request.app.state.db_pool
    async with db_pool.acquire() as conn:
        plans = await conn.fetch(
            """SELECT id, session_date, version, status, generated_by, created_at
               FROM plans ORDER BY session_date DESC, version DESC
               LIMIT $1 OFFSET $2""",
            limit, offset,
        )
        total = await conn.fetchval("SELECT COUNT(*) FROM plans")
    return {"plans": [dict(p) for p in plans], "total": total}
