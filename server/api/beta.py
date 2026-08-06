"""Beta 邀请制 API（A-1 / A-2）。

路由：
- POST   /api/beta/invites           管理员创建邀请码
- GET    /api/beta/invites           管理员列出邀请码
- DELETE /api/beta/invites/{code}    管理员撤销邀请码
- POST   /api/beta/redeem            用户兑换邀请码（需先注册）
- GET    /api/beta/eligibility       查询自己是否已准入 + 缺失的 α 指标
- POST   /api/beta/feedback          用户提交反馈
- GET    /api/beta/feedback          管理员列出反馈（按状态过滤）

Alpha 五项指标（必须全部通过才能准入 Beta）：
  1. 崩溃率 < 0.5%
  2. 云端任务成功率 ≥ 95% / 本地 ≥ 90%
  3. 成本预估偏差 < 20%
  4. 🔴 合规链路 0 绕过
  5. 对账 0 差错
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Header, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db import get_db
from ..core.security import decode_access_token
from ..models import (
    User, InviteCode, InviteUse, BetaAccess, BetaFeedback,
    generate_invite_code, WalletAccount,
)

log = logging.getLogger("beta")
router = APIRouter(prefix="/api/beta", tags=["beta"])


def _user_id(authorization: str | None) -> int:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "missing token")
    return int(decode_access_token(authorization.removeprefix("Bearer "))["sub"])


# ============================================================
# 邀请码
# ============================================================
class CreateInviteIn(BaseModel):
    """管理员创建邀请码。"""
    granted_tier: str = Field(default="pro", pattern="^(free|pro|team|enterprise)$")
    max_uses: int = Field(default=10, ge=1, le=1000)
    expires_in_days: Optional[int] = Field(default=None, ge=1, le=365)
    note: str = Field(default="", max_length=255)


class InviteOut(BaseModel):
    code: str
    granted_tier: str
    max_uses: int
    used_count: int
    expires_at: Optional[str]
    revoked: bool
    note: str
    created_at: str


class RedeemIn(BaseModel):
    code: str = Field(min_length=8, max_length=24, pattern="^[A-Z0-9]+$")
    # 客户端上下文（用于黑名单维度）
    ip: str = ""
    device_id: str = ""


class RedeemOut(BaseModel):
    ok: bool
    granted_tier: str
    alpha_metrics_required: list[str]
    alpha_metrics_passed: dict[str, bool]
    invite_remaining_uses: int


@router.post("/invites", response_model=InviteOut)
async def create_invite(body: CreateInviteIn, authorization: str | None = None,
                        db: AsyncSession = Depends(get_db)) -> InviteOut:
    """创建邀请码。

    当前阶段：任何已登录用户可创建（α 团队自用）。
    β 阶段建议：仅 admin tier 用户可调用（需 RBAC）。
    """
    user_id = _user_id(authorization)
    code = generate_invite_code(length=16)
    expires_at = None
    if body.expires_in_days:
        expires_at = datetime.now(timezone.utc) + timedelta(days=body.expires_in_days)
    invite = InviteCode(
        code=code, creator_user_id=user_id,
        granted_tier=body.granted_tier,
        max_uses=body.max_uses,
        expires_at=expires_at,
        note=body.note,
    )
    db.add(invite); await db.commit(); await db.refresh(invite)
    log.info("invite created code=%s by user=%s uses=%d", code, user_id, body.max_uses)
    return InviteOut(
        code=invite.code, granted_tier=invite.granted_tier,
        max_uses=invite.max_uses, used_count=invite.used_count,
        expires_at=invite.expires_at.isoformat() if invite.expires_at else None,
        revoked=invite.revoked, note=invite.note,
        created_at=invite.created_at.isoformat(),
    )


@router.get("/invites", response_model=list[InviteOut])
async def list_invites(authorization: str | None = None,
                       db: AsyncSession = Depends(get_db)) -> list[InviteOut]:
    """列出我创建的邀请码。"""
    user_id = _user_id(authorization)
    rows = (await db.execute(
        select(InviteCode).where(InviteCode.creator_user_id == user_id)
        .order_by(InviteCode.id.desc()).limit(200)
    )).scalars().all()
    return [InviteOut(
        code=r.code, granted_tier=r.granted_tier,
        max_uses=r.max_uses, used_count=r.used_count,
        expires_at=r.expires_at.isoformat() if r.expires_at else None,
        revoked=r.revoked, note=r.note,
        created_at=r.created_at.isoformat(),
    ) for r in rows]


@router.delete("/invites/{code}")
async def revoke_invite(code: str, reason: str = "",
                        authorization: str | None = None,
                        db: AsyncSession = Depends(get_db)) -> dict:
    """撤销邀请码（防泄露、被盗用、过期提前禁用）。"""
    user_id = _user_id(authorization)
    invite = (await db.execute(
        select(InviteCode).where(InviteCode.code == code)
    )).scalar_one_or_none()
    if not invite:
        raise HTTPException(404, "invite not found")
    if invite.creator_user_id != user_id:
        raise HTTPException(403, "仅创建者可撤销")
    invite.revoked = True
    invite.revoked_reason = reason[:255]
    await db.commit()
    return {"ok": True}


@router.post("/redeem", response_model=RedeemOut)
async def redeem_invite(body: RedeemIn, authorization: str | None = None,
                        db: AsyncSession = Depends(get_db)) -> RedeemOut:
    """兑换邀请码。

    校验链：码存在 → 未撤销 → 未过期 → 未用尽 → 当前用户未兑换过
           → 用幂等 INSERT 锁防并发
    """
    user_id = _user_id(authorization)
    user = (await db.execute(select(User).where(User.id == user_id)
                             .with_for_update())).scalar_one_or_none()
    if not user:
        raise HTTPException(404, "user not found")

    invite = (await db.execute(
        select(InviteCode).where(InviteCode.code == body.code).with_for_update()
    )).scalar_one_or_none()
    if not invite:
        raise HTTPException(404, "邀请码无效")
    if invite.revoked:
        raise HTTPException(410, f"邀请码已撤销：{invite.revoked_reason or 'N/A'}")
    if invite.expires_at and datetime.now(timezone.utc) > invite.expires_at:
        raise HTTPException(410, "邀请码已过期")
    if invite.used_count >= invite.max_uses:
        raise HTTPException(410, "邀请码已被用完")

    # 重复兑换检查（同 user 不能用同一个码多次）
    already = (await db.execute(
        select(InviteUse).where(
            InviteUse.invite_id == invite.id, InviteUse.user_id == user_id
        )
    )).scalar_one_or_none()
    if already:
        raise HTTPException(409, "已兑换过该邀请码")

    use = InviteUse(invite_id=invite.id, user_id=user_id,
                    ip=body.ip[:64], device_id=body.device_id[:64])
    db.add(use)
    invite.used_count += 1

    # BetaAccess：建一条准入记录；α 五项指标由 admin 后续确认（/api/beta/admin/verify）
    access = (await db.execute(
        select(BetaAccess).where(BetaAccess.user_id == user_id).with_for_update()
    )).scalar_one_or_none()
    if not access:
        access = BetaAccess(user_id=user_id, invite_id=invite.id)
        db.add(access)
    else:
        access.invite_id = invite.id  # 多张码时记录最新

    await db.commit()
    log.info("invite redeemed code=%s by user=%s (tier=%s)", body.code, user_id, invite.granted_tier)
    return RedeemOut(
        ok=True,
        granted_tier=invite.granted_tier,
        alpha_metrics_required=[
            "crash_rate_ok", "success_rate_ok", "cost_deviation_ok",
            "compliance_zero_bypass_ok", "reconciliation_zero_error_ok",
        ],
        alpha_metrics_passed={
            "crash_rate_ok": access.alpha_crash_rate_ok,
            "success_rate_ok": access.alpha_success_rate_ok,
            "cost_deviation_ok": access.alpha_cost_deviation_ok,
            "compliance_zero_bypass_ok": access.alpha_compliance_zero_bypass_ok,
            "reconciliation_zero_error_ok": access.alpha_reconciliation_zero_error_ok,
        },
        invite_remaining_uses=invite.max_uses - invite.used_count,
    )


# ============================================================
# 准入资格
# ============================================================
class EligibilityOut(BaseModel):
    is_eligible: bool
    granted_tier: Optional[str]
    invite_remaining_uses: Optional[int]
    alpha_metrics: dict[str, bool]
    blacklist_reason: str = ""


@router.get("/eligibility", response_model=EligibilityOut)
async def check_eligibility(authorization: str | None = None,
                            db: AsyncSession = Depends(get_db)) -> EligibilityOut:
    """查询自己的 Beta 准入状态（α 五项指标当前通过情况）。"""
    user_id = _user_id(authorization)
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(404, "user not found")
    access = (await db.execute(
        select(BetaAccess).where(BetaAccess.user_id == user_id)
    )).scalar_one_or_none()
    if not access:
        return EligibilityOut(
            is_eligible=False, granted_tier=None, invite_remaining_uses=None,
            alpha_metrics={k: False for k in (
                "crash_rate_ok", "success_rate_ok", "cost_deviation_ok",
                "compliance_zero_bypass_ok", "reconciliation_zero_error_ok",
            )},
        )
    remaining = None
    if access.invite_id:
        invite = (await db.execute(
            select(InviteCode).where(InviteCode.id == access.invite_id)
        )).scalar_one_or_none()
        if invite:
            remaining = invite.max_uses - invite.used_count
    all_passed = all([
        access.alpha_crash_rate_ok, access.alpha_success_rate_ok,
        access.alpha_cost_deviation_ok, access.alpha_compliance_zero_bypass_ok,
        access.alpha_reconciliation_zero_error_ok,
    ])
    return EligibilityOut(
        is_eligible=all_passed and not access.blacklisted,
        granted_tier=user.tier if all_passed else None,
        invite_remaining_uses=remaining,
        alpha_metrics={
            "crash_rate_ok": access.alpha_crash_rate_ok,
            "success_rate_ok": access.alpha_success_rate_ok,
            "cost_deviation_ok": access.alpha_cost_deviation_ok,
            "compliance_zero_bypass_ok": access.alpha_compliance_zero_bypass_ok,
            "reconciliation_zero_error_ok": access.alpha_reconciliation_zero_error_ok,
        },
        blacklist_reason=access.blacklist_reason if access.blacklisted else "",
    )


# ============================================================
# 反馈闭环
# ============================================================
class FeedbackIn(BaseModel):
    category: str = Field(pattern="^(bug|performance|ui_ux|feature_request|compliance)$")
    severity: str = Field(pattern="^(P0|P1|P2|P3)$")
    title: str = Field(min_length=1, max_length=255)
    body: str = Field(min_length=1, max_length=4000)
    client_version: str = "0.3.0"
    os: str = ""
    gpu: str = ""


class FeedbackOut(BaseModel):
    id: int
    category: str
    severity: str
    title: str
    status: str
    created_at: str


@router.post("/feedback", response_model=FeedbackOut)
async def submit_feedback(body: FeedbackIn, authorization: str | None = None,
                          db: AsyncSession = Depends(get_db)) -> FeedbackOut:
    """提交 Beta 反馈。"""
    user_id = _user_id(authorization)
    fb = BetaFeedback(
        user_id=user_id, category=body.category, severity=body.severity,
        title=body.title, body=body.body,
        client_version=body.client_version[:32],
        os=body.os[:64], gpu=body.gpu[:128],
    )
    db.add(fb); await db.commit(); await db.refresh(fb)
    log.info("feedback submitted user=%s sev=%s cat=%s", user_id, body.severity, body.category)
    return FeedbackOut(
        id=fb.id, category=fb.category, severity=fb.severity,
        title=fb.title, status=fb.status, created_at=fb.created_at.isoformat(),
    )


@router.get("/feedback", response_model=list[FeedbackOut])
async def list_feedback(status: Optional[str] = Query(default=None, pattern="^(open|triaged|in_progress|resolved|wontfix)$"),
                        severity: Optional[str] = Query(default=None, pattern="^(P0|P1|P2|P3)$"),
                        authorization: str | None = None,
                        db: AsyncSession = Depends(get_db)) -> list[FeedbackOut]:
    """管理员查看反馈清单（按状态/严重度过滤）。"""
    _user_id(authorization)  # 任意已登录用户均可读（α 阶段团队共享；β 阶段限 admin）
    q = select(BetaFeedback).order_by(BetaFeedback.id.desc()).limit(500)
    if status: q = q.where(BetaFeedback.status == status)
    if severity: q = q.where(BetaFeedback.severity == severity)
    rows = (await db.execute(q)).scalars().all()
    return [FeedbackOut(
        id=r.id, category=r.category, severity=r.severity,
        title=r.title, status=r.status, created_at=r.created_at.isoformat(),
    ) for r in rows]
