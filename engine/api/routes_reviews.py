"""Review routes — EOD, weekly, per-trade reviews."""

import logging
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request

from engine.api.app import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/eod/{review_date}")
async def eod_review(review_date: str, request: Request, user: dict = Depends(get_current_user)):
    db_pool = request.app.state.db_pool
    d = date.fromisoformat(review_date)
    async with db_pool.acquire() as conn:
        review = await conn.fetchrow(
            """SELECT * FROM retrospectives
               WHERE session_date = $1 AND review_type = 'eod'
               ORDER BY created_at DESC LIMIT 1""",
            d,
        )
    if not review:
        raise HTTPException(status_code=404, detail="EOD review not found")
    return dict(review)


@router.get("/weekly/{review_date}")
async def weekly_review(review_date: str, request: Request, user: dict = Depends(get_current_user)):
    db_pool = request.app.state.db_pool
    d = date.fromisoformat(review_date)
    async with db_pool.acquire() as conn:
        review = await conn.fetchrow(
            """SELECT * FROM retrospectives
               WHERE session_date = $1 AND review_type = 'weekly'
               ORDER BY created_at DESC LIMIT 1""",
            d,
        )
    if not review:
        raise HTTPException(status_code=404, detail="Weekly review not found")
    return dict(review)


@router.get("/trade/{position_id}")
async def trade_review(position_id: int, request: Request, user: dict = Depends(get_current_user)):
    db_pool = request.app.state.db_pool
    async with db_pool.acquire() as conn:
        review = await conn.fetchrow(
            """SELECT * FROM retrospectives
               WHERE position_id = $1 AND review_type = 'trade'
               ORDER BY created_at DESC LIMIT 1""",
            position_id,
        )
    if not review:
        raise HTTPException(status_code=404, detail="Trade review not found")
    return dict(review)


@router.get("/list")
async def list_reviews(
    request: Request,
    limit: int = 20,
    offset: int = 0,
    review_type: str = None,
    user: dict = Depends(get_current_user),
):
    db_pool = request.app.state.db_pool
    query = "SELECT * FROM retrospectives WHERE 1=1"
    params = []
    idx = 1
    if review_type:
        query += f" AND review_type = ${idx}"
        params.append(review_type)
        idx += 1
    count_query = query.replace("SELECT *", "SELECT COUNT(*)")
    query += f" ORDER BY created_at DESC LIMIT ${idx} OFFSET ${idx+1}"
    params.extend([limit, offset])
    async with db_pool.acquire() as conn:
        reviews = await conn.fetch(query, *params)
        total = await conn.fetchval(count_query, *params[:-2])
    return {"reviews": [dict(r) for r in reviews], "total": total}
