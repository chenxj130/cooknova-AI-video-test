"""账户注册/登录。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db import get_db
from ..core.security import create_access_token, hash_password, verify_password
from ..models import User, WalletAccount

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterIn(BaseModel):
    email: EmailStr
    password: str
    display_name: str = ""


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class AuthOut(BaseModel):
    user_id: int
    access_token: str
    display_name: str


@router.post("/register", response_model=AuthOut, status_code=201)
async def register(body: RegisterIn, db: AsyncSession = Depends(get_db)) -> AuthOut:
    exists = (await db.execute(select(User).where(User.email == body.email))).scalar_one_or_none()
    if exists:
        raise HTTPException(409, "email already registered")
    u = User(email=body.email, password_hash=hash_password(body.password), display_name=body.display_name)
    db.add(u); await db.flush()
    db.add(WalletAccount(user_id=u.id, balance_cny=0))
    await db.commit()
    token = create_access_token(str(u.id))
    return AuthOut(user_id=u.id, access_token=token, display_name=u.display_name)


@router.post("/login", response_model=AuthOut)
async def login(body: LoginIn, db: AsyncSession = Depends(get_db)) -> AuthOut:
    u = (await db.execute(select(User).where(User.email == body.email))).scalar_one_or_none()
    if not u or not verify_password(body.password, u.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid credentials")
    token = create_access_token(str(u.id))
    return AuthOut(user_id=u.id, access_token=token, display_name=u.display_name)