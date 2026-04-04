"""Auth routes — login only. JWT set as httpOnly cookie."""

import logging

import bcrypt
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from engine.api.app import create_jwt_token

logger = logging.getLogger(__name__)

router = APIRouter()


class LoginRequest(BaseModel):
    email: str
    password: str


@router.post("/login")
async def login(body: LoginRequest, request: Request, response: Response):
    settings = request.app.state.settings
    if not body.email or not body.password:
        raise HTTPException(status_code=400, detail="Email and password required")
    if body.email != settings.TRADER_EMAIL:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    if not bcrypt.checkpw(body.password.encode(), settings.TRADER_PASSWORD_HASH.encode()):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token = create_jwt_token(body.email, settings)
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        samesite="lax",
        secure=True,
        max_age=settings.JWT_EXPIRY_HOURS * 3600,
    )
    return {"status": "authenticated", "email": body.email}


@router.post("/logout")
async def logout(response: Response):
    response.delete_cookie("access_token")
    return {"status": "logged_out"}
