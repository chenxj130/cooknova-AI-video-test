"""钱包：充值、消费、对账。"""
from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db import get_db
from ..core.security import create_access_token, decode_access_token
from ..models import User, WalletAccount, WalletTxn

router = APIRouter(prefix="/api/wallet", tags=["wallet"])


def _user_id(authorization: str | None) -> int:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "missing token")
    token = authorization.removeprefix("Bearer ")
    payload = decode_access_token(token)
    return int(payload["sub"])


class TopUpIn(BaseModel):
    amount_cny: Decimal
    channel: str = "mock"  # 生产对接支付
    # 安全审计 C-6: 幂等键（生产环境用于防渠道端重复回调）
    idempotency_key: str = ""


# 安全审计 C-6: 单笔充值上限（防反洗钱 / 接口误用）
MAX_TOPUP_AMOUNT_CNY = Decimal("100000")


class TxnOut(BaseModel):
    id: int
    direction: str
    amount_cny: Decimal
    reason: str
    occurred_at: str


@router.post("/topup")
async def topup(body: TopUpIn, authorization: str | None = None, db: AsyncSession = Depends(get_db)) -> dict:
    """M0 演示：mock 充值到账（生产对接支付宝/微信）。
    安全审计 C-6 增强：
      - P1-幂等：相同 idempotency_key 在窗口内不重复入账
      - P1-上限：单笔 ≤ MAX_TOPUP_AMOUNT_CNY
      - P2-并发：行锁防止同 user 并发充值 race condition
    """
    user_id = _user_id(authorization)
    amount = Decimal(body.amount_cny)
    if amount <= 0:
        raise HTTPException(400, "amount must be positive")
    if amount > MAX_TOPUP_AMOUNT_CNY:
        raise HTTPException(400, f"单笔充值上限 {MAX_TOPUP_AMOUNT_CNY} 元")
    idem = (body.idempotency_key or "").strip()
    if idem and len(idem) > 64:
        raise HTTPException(400, "idempotency_key 过长（≤64）")

    if idem:
        existing = (await db.execute(
            select(WalletTxn).where(
                WalletTxn.account_id == user_id,
                WalletTxn.reason == f"topup:{body.channel}:idem:{idem}",
            )
        )).scalar_one_or_none()
        if existing:
            acct = (await db.execute(
                select(WalletAccount).where(WalletAccount.user_id == user_id)
            )).scalar_one()
            return {"balance_cny": float(acct.balance_cny), "idempotent_replay": True}

    # 行锁：相同 user 的并发充值串行化
    acct = (await db.execute(
        select(WalletAccount).where(WalletAccount.user_id == user_id).with_for_update()
    )).scalar_one()
    acct.balance_cny = Decimal(acct.balance_cny) + amount
    reason = f"topup:{body.channel}"
    if idem:
        reason = f"{reason}:idem:{idem}"
    db.add(WalletTxn(account_id=acct.id, direction="in", amount_cny=amount,
                     reason=reason, task_id=idem or ""))
    await db.commit()
    return {"balance_cny": float(acct.balance_cny)}


@router.get("/balance")
async def balance(authorization: str | None = None, db: AsyncSession = Depends(get_db)) -> dict:
    user_id = _user_id(authorization)
    acct = (await db.execute(select(WalletAccount).where(WalletAccount.user_id == user_id))).scalar_one()
    return {"balance_cny": float(acct.balance_cny)}


@router.get("/txns", response_model=list[TxnOut])
async def txns(authorization: str | None = None, db: AsyncSession = Depends(get_db)) -> list[TxnOut]:
    user_id = _user_id(authorization)
    acct = (await db.execute(select(WalletAccount).where(WalletAccount.user_id == user_id))).scalar_one()
    rows = (await db.execute(select(WalletTxn).where(WalletTxn.account_id == acct.id)
                             .order_by(WalletTxn.id.desc()).limit(100))).scalars().all()
    return [TxnOut(id=r.id, direction=r.direction, amount_cny=Decimal(r.amount_cny),
                   reason=r.reason, occurred_at=r.occurred_at.isoformat()) for r in rows]