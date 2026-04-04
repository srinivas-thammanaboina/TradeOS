"""
FastAPI app factory — creates the TradeOS API with:
- CORS middleware (configurable origins)
- JWT auth helpers (cookie + bearer header)
- WebSocket endpoint for live dashboard feed
- /health endpoint with real dependency checks
- Route registration for all API modules

Auth is enforced per-route via get_current_user dependency, not global middleware.
"""

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
import redis.asyncio as aioredis
from fastapi import FastAPI, Depends, HTTPException, WebSocket, WebSocketDisconnect, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer

from engine.config import Settings
from engine.domain.trading_date import trading_date_today

logger = logging.getLogger(__name__)

security = HTTPBearer(auto_error=False)


def create_app(settings: Settings, db_pool, redis_client: Optional[aioredis.Redis] = None) -> FastAPI:
    """Create and configure the FastAPI app."""

    app = FastAPI(title="TradeOS Futures API", version="0.1.0")

    import os
    cors_origins = [
        f"https://{settings.BOT_SUBDOMAIN}",
        f"http://{settings.BOT_SUBDOMAIN}",
    ]
    if os.environ.get("ENABLE_DEV_CORS", "").lower() in ("true", "1", "yes"):
        cors_origins.append("http://localhost:3000")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.settings = settings
    app.state.db_pool = db_pool
    app.state.redis = redis_client
    app.state.ws_clients: list[WebSocket] = []

    from engine.api.routes_auth import router as auth_router
    from engine.api.routes_plan import router as plan_router
    from engine.api.routes_trades import router as trades_router
    from engine.api.routes_reviews import router as reviews_router
    from engine.api.routes_debate import router as debate_router
    from engine.api.routes_memory import router as memory_router
    from engine.api.routes_market_state import router as market_state_router
    from engine.api.routes_playbooks import router as playbooks_router
    from engine.api.routes_risk import router as risk_router
    from engine.api.routes_quality import router as quality_router
    from engine.api.routes_experiments import router as experiments_router
    from engine.api.routes_exports import router as exports_router

    app.include_router(auth_router, prefix="/auth", tags=["auth"])
    app.include_router(plan_router, prefix="/api/plan", tags=["plan"])
    app.include_router(trades_router, prefix="/api", tags=["trades"])
    app.include_router(reviews_router, prefix="/api/reviews", tags=["reviews"])
    app.include_router(debate_router, prefix="/api/debate", tags=["debate"])
    app.include_router(memory_router, prefix="/api", tags=["memory"])
    app.include_router(market_state_router, prefix="/api/market-state", tags=["market-state"])
    app.include_router(playbooks_router, prefix="/api/playbooks", tags=["playbooks"])
    app.include_router(risk_router, prefix="/api/risk", tags=["risk"])
    app.include_router(quality_router, prefix="/api", tags=["quality", "health"])
    app.include_router(experiments_router, prefix="/api/experiments", tags=["experiments"])
    app.include_router(exports_router, prefix="/api/exports", tags=["exports"])

    @app.get("/health")
    async def health():
        import time
        db_ok = False
        db_latency_ms = -1
        redis_ok = False
        redis_latency_ms = -1

        # Real DB health check with latency
        try:
            t0 = time.monotonic()
            async with db_pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
            db_latency_ms = int((time.monotonic() - t0) * 1000)
            db_ok = True
        except Exception:
            pass

        # Real Redis health check — don't trust stub ping
        redis_is_stub = getattr(app.state, "redis_is_stub", False)
        if redis_is_stub:
            redis_ok = False  # Stub — report as disconnected
        else:
            try:
                if redis_client:
                    t0 = time.monotonic()
                    await redis_client.ping()
                    redis_latency_ms = int((time.monotonic() - t0) * 1000)
                    redis_ok = True
            except Exception:
                pass

        # Broker health — check if adapter is available on app.state
        broker_status = "not_configured"
        if hasattr(app.state, "broker_adapter") and app.state.broker_adapter:
            try:
                await app.state.broker_adapter.get_account()
                broker_status = "connected"
            except Exception:
                broker_status = "disconnected"

        # Session state
        sessions_completed = 0
        phase = settings.BOT_PHASE
        active_plan = None
        halted = False
        try:
            async with db_pool.acquire() as conn:
                sessions_completed = await conn.fetchval(
                    "SELECT COUNT(*) FROM daily_sessions WHERE closed_at IS NOT NULL"
                ) or 0
                override = await conn.fetchrow(
                    """SELECT details FROM operator_actions
                       WHERE action_type = 'phase_override'
                       ORDER BY created_at DESC LIMIT 1"""
                )
                if override and override["details"]:
                    phase = override["details"].get("phase", phase)
                elif sessions_completed >= 30:
                    phase = "apprentice"

                # Check today's plan and halt status
                today = trading_date_today()
                plan_row = await conn.fetchrow(
                    "SELECT id, status FROM plans WHERE session_date = $1 ORDER BY version DESC LIMIT 1",
                    today,
                )
                if plan_row:
                    active_plan = {"id": plan_row["id"], "status": plan_row["status"]}

                session_row = await conn.fetchrow(
                    "SELECT halted, halt_reason FROM daily_sessions WHERE session_date = $1",
                    today,
                )
                if session_row:
                    halted = session_row["halted"]
        except Exception:
            pass

        # Overall status
        all_ok = db_ok and redis_ok and broker_status != "disconnected" and not halted
        status = "ok" if all_ok else "degraded" if db_ok else "critical"

        return {
            "status": status,
            "product_name": settings.PRODUCT_NAME,
            "trading_domain": settings.TRADING_DOMAIN,
            "phase": phase,
            "halted": halted,
            "dependencies": {
                "db": {"status": "connected" if db_ok else "disconnected", "latency_ms": db_latency_ms},
                "redis": {"status": "connected" if redis_ok else "disconnected", "latency_ms": redis_latency_ms},
                "broker": {"status": broker_status, "adapter": settings.BROKER_ADAPTER},
            },
            "active_plan": active_plan,
            "sessions_completed": sessions_completed,
            "primary_instrument": settings.PRIMARY_INSTRUMENT,
        }

    @app.websocket("/ws")
    async def websocket_endpoint(ws: WebSocket):
        # Validate JWT from cookie or query param
        token = ws.cookies.get("access_token") or ws.query_params.get("token")
        if token:
            try:
                verify_jwt_token(token, settings)
            except HTTPException:
                await ws.close(code=4001, reason="Invalid token")
                return
        # Allow unauthenticated in dev mode only
        elif not os.environ.get("ENABLE_DEV_CORS"):
            await ws.close(code=4001, reason="Authentication required")
            return

        await ws.accept()
        app.state.ws_clients.append(ws)
        try:
            while True:
                data = await ws.receive_text()
                if data == "ping":
                    await ws.send_text("pong")
        except WebSocketDisconnect:
            pass
        finally:
            if ws in app.state.ws_clients:
                app.state.ws_clients.remove(ws)

    return app


def create_jwt_token(user_id: str, settings: Settings) -> str:
    payload = {
        "sub": user_id,
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(hours=settings.JWT_EXPIRY_HOURS),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")


def verify_jwt_token(token: str, settings: Settings) -> dict:
    try:
        return jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")


async def get_current_user(request: Request) -> dict:
    settings = request.app.state.settings
    token = request.cookies.get("access_token")
    if not token:
        auth = request.headers.get("Authorization")
        if auth and auth.startswith("Bearer "):
            token = auth[7:]
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return verify_jwt_token(token, settings)


async def broadcast_ws(app: FastAPI, event: dict) -> None:
    data = json.dumps(event, default=str)
    disconnected = []
    for ws in app.state.ws_clients:
        try:
            await ws.send_text(data)
        except Exception:
            disconnected.append(ws)
    for ws in disconnected:
        if ws in app.state.ws_clients:
            app.state.ws_clients.remove(ws)
