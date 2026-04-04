"""Debate routes — open items, respond, trader-initiated debates, history."""

import json
import logging
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from typing import Optional

from engine.api.app import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter()


class DebateResponseRequest(BaseModel):
    response: str
    trader_notes: Optional[str] = None


class TraderDebateRequest(BaseModel):
    proposal: str


@router.get("/open")
async def open_debates(request: Request, user: dict = Depends(get_current_user)):
    db_pool = request.app.state.db_pool
    async with db_pool.acquire() as conn:
        items = await conn.fetch(
            "SELECT * FROM debate_items WHERE status = 'open' ORDER BY priority_score DESC"
        )
    return {"items": [dict(i) for i in items]}


@router.get("/history")
async def debate_history(
    request: Request, limit: int = 20, offset: int = 0,
    user: dict = Depends(get_current_user),
):
    db_pool = request.app.state.db_pool
    async with db_pool.acquire() as conn:
        items = await conn.fetch(
            """SELECT * FROM debate_items WHERE status != 'open'
               ORDER BY resolved_at DESC LIMIT $1 OFFSET $2""",
            limit, offset,
        )
        total = await conn.fetchval("SELECT COUNT(*) FROM debate_items WHERE status != 'open'")
    return {"items": [dict(i) for i in items], "total": total}


@router.get("/{item_id}")
async def get_debate_item(item_id: int, request: Request, user: dict = Depends(get_current_user)):
    db_pool = request.app.state.db_pool
    async with db_pool.acquire() as conn:
        item = await conn.fetchrow("SELECT * FROM debate_items WHERE id = $1", item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Debate item not found")
    return dict(item)


@router.post("/{item_id}/respond")
async def respond_to_debate(
    item_id: int, body: DebateResponseRequest, request: Request,
    user: dict = Depends(get_current_user),
):
    db_pool = request.app.state.db_pool
    settings = request.app.state.settings
    valid_responses = {"agree", "disagree", "needs_data", "modify"}
    if body.response not in valid_responses:
        raise HTTPException(status_code=400, detail=f"Response must be one of {valid_responses}")

    async with db_pool.acquire() as conn:
        item = await conn.fetchrow("SELECT * FROM debate_items WHERE id = $1", item_id)
        if not item:
            raise HTTPException(status_code=404, detail="Debate item not found")
        if item["status"] != "open":
            raise HTTPException(status_code=400, detail="Debate item is not open")

    from engine.retrospection.debate_engine import DebateEngine
    debate = DebateEngine(settings, db_pool)
    rebuttal = await debate.process_trader_response(item_id, body.response, body.trader_notes)
    outcome_map = {"agree": "agreed", "disagree": "disagreed", "needs_data": "needs_data", "modify": "modified"}
    await debate.finalize_debate_item(item_id, outcome_map[body.response])

    async with db_pool.acquire() as conn:
        await conn.execute(
            """INSERT INTO operator_actions (action_type, target_type, target_id, details, operator)
               VALUES ('debate_response', 'debate', $1, $2, $3)""",
            item_id, json.dumps({"response": body.response, "notes": body.trader_notes}),
            user.get("sub", "trader"),
        )
    return {"item_id": item_id, "response": body.response, "rebuttal": rebuttal}


@router.post("/open-trader")
async def open_trader_debate(
    body: TraderDebateRequest, request: Request,
    user: dict = Depends(get_current_user),
):
    db_pool = request.app.state.db_pool
    settings = request.app.state.settings
    today = date.today()

    from engine.retrospection.debate_engine import DebateEngine
    debate = DebateEngine(settings, db_pool)
    try:
        item_id = await debate.open_trader_debate(body.proposal, today)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    async with db_pool.acquire() as conn:
        await conn.execute(
            """INSERT INTO operator_actions (action_type, target_type, target_id, details, operator)
               VALUES ('open_trader_debate', 'debate', $1, $2, $3)""",
            item_id, json.dumps({"proposal": body.proposal[:200]}),
            user.get("sub", "trader"),
        )
    return {"item_id": item_id, "status": "open"}
