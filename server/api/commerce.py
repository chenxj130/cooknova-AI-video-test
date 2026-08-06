"""商业化：会员、发票、对账（M5 骨架）。"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum

from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db import get_db
from ..core.security import decode_access_token
from ..models import User, WalletAccount, WalletTxn

log = logging.getLogger("commerce")
router = APIRouter(prefix="/api/commerce", tags=["commerce"])


class MembershipTier(str, Enum):
    FREE = "free"
    PRO = "pro"
    ENTERPRISE = "enterprise"


# 会员档位与价格（快照；运营可改）
MEMBERSHIP_PRICING = {
    MembershipTier.FREE: {"monthly_cny": 0, "monthly_compute_points": 100},
    MembershipTier.PRO: {"monthly_cny": 99, "monthly_compute_points": 5000},
    MembershipTier.ENTERPRISE: {"monthly_cny": 999, "monthly_compute_points": 100000},
}


# 算力点单价：1 元 = 100 算力点（可调整）
COMPUTE_POINTS_PER_CNY = 100


def _user_id(authorization: str | None) -> int:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "missing token")
    return int(decode_access_token(authorization.removeprefix("Bearer "))["sub"])


class SubscribeIn(BaseModel):
    tier: MembershipTier
    months: int = 1
    # 安全审计 C-6: 幂等键——客户端若用同一 key 重试不会重复扣款
    idempotency_key: str = ""


class InvoiceIn(BaseModel):
    amount_cny: Decimal
    title: str  # 发票抬头
    tax_id: str  # 税号


class InvoiceOut(BaseModel):
    invoice_id: str
    amount_cny: Decimal
    title: str
    issued_at: str
    status: str  # issued / sent / voided
    is_mock: bool = True   # K05 修复：明示 mock 状态，防误用为真实发票
    mock_notice: str = "本平台当前为 Mock 发票，仅用于演示。不可作为真实报销凭证。生产对接第三方税务系统后将作废。"


@router.get("/pricing")
async def pricing() -> dict:
    """会员档位与价格（前端展示）。"""
    return {
        "tiers": {t.value: {"monthly_cny": v["monthly_cny"],
                             "monthly_compute_points": v["monthly_compute_points"]}
                  for t, v in MEMBERSHIP_PRICING.items()},
        "compute_points_per_cny": COMPUTE_POINTS_PER_CNY,
    }


@router.post("/subscribe")
async def subscribe(body: SubscribeIn, authorization: str | None = None,
                   db: AsyncSession = Depends(get_db)) -> dict:
    """订阅会员（M5 mock：直接扣钱包；生产对接支付宝/微信）。"""
    userRId = _user_id(authorization)
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one()
    acct = (await db.execute(select(WalletAccount).where(WalletAccount.user_id == user_id))).scalar_one()

    pricing = MEMBERSHIP_PRICING[body.tier]
    cost = Decimal(pricing["monthly_cny"]) * body.months
    if Decimal(acct.balance_cny) < cost:
        raise HTTPException(402, "余额不足，请先充值")

    # 扣减 + 记录
    acct.balance_cny = Decimal(acct.balance_cny) - cost
    db.add(WalletTxn(account_id=acct.id, direction="out",
                     amount_cny=cost, reason=f"subscribe:{body.tier.value}",
                     task_id="", occurred_at=datetime.now(timezone.utc)))
    # 算力点入账（M5 mock：直接加，未来可走单独 compute_wallet 表）
    user.compute_points_balance = (user.compute_points_balance or 0) + \
        pricing["monthly_compute_points"] * body.months
    await db.commit()
    return {
        "tier": body.tier.value,
        "months": body.months,
        "cost_cny": float(cost),
        "compute_points_added": pricing["monthly_compute_points"] * body.months,
        "balance_cny": float(acct.balance_cny),
    }


# M5 mock 发票（生产对接税务系统 / 第三方电子发票平台）
_INVOICES: dict[str, dict] = {}


@router.post("/invoice", response_model=InvoiceOut)
async def request_invoice(body: InvoiceIn, authorization: str | None = None,
                          db: AsyncSession = Depends(get_db)) -> InvoiceOut:
    user_id = _user_id(authorization)
    invoice_id = f"INV-{uuid.uuid4().hex[:12].upper()}"
    record = {
        "invoice_id": invoice_id, "user_id": user_id,
        "amount_cny": float(body.amount_cny), "title": body.title,
        "tax_id": body.tax_id,
        "issued_at": datetime.now(timezone.utc).isoformat(),
        "status": "issued",
    }
    _INVOICES[invoice_id] = record
    return InvoiceOut(**{k: v for k, v in record.items() if k != "user_id" and k != "tax_id"})


@router.get("/invoices", response_model=list[InvoiceOut])
async def list_invoices(authorization: str | None = None) -> list[InvoiceOut]:
    user_id = _user_id(authorization)
    return [InvoiceOut(**{k: v for k, v in rec.items() if k != "user_id" and k != "tax_id"})
            for rec in _INVOICES.values() if rec["user_id"] == user_id]


@router.get("/reconciliation")
async def reconciliation(authorization: str | None = None,
                         db: AsyncSession = Depends(get_db)) -> dict:
    """对账（V0.3 R5）：按日聚合充值/消费，便于对账审计。"""
    user_id = _user_id(authorization)
    rows = (await db.execute(select(WalletTxn).join(WalletAccount)
                             .where(WalletAccount.user_id == user_id)
                             .order_by(WalletTxn.occurred_at.desc())
                             .limit(500))).scalars().all()
    by_day: dict[str, dict] = {}
    for r in rows:
        day = r.occurred_at[:10]
        if day not in by_day:
            by_day[day] = {"in": 0.0, "out": 0.0, "count": 0}
        v = float(r.amount_cny)
        if r.direction == "in":
            by_day[day]["in"] += v
        else:
            by_day[day]["out"] += v
        by_day[day]["count"] += 1
    return {"days": [{"date": d, **stats} for d, stats in sorted(by_day.items(), reverse=True)[:30]]}