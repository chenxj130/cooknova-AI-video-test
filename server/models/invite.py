"""邀请码 / Beta 准入 / 反馈闭环（A-1 / A-2）。

数据模型：
- InviteCode：邀请码（一次性生成，可多次兑换，受 max_uses 与 expires_at 约束）
- InviteUse：每次兑换记录（防重放 + 审计）
- BetaAccess：用户通过 Beta 准入后的访问权
- BetaFeedback：用户反馈
"""
from __future__ import annotations

import secrets
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import String, Integer, ForeignKey, DateTime, Boolean, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.db import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ============================================================
# 邀请码
# ============================================================
class InviteCode(Base):
    __tablename__ = "invite_code"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # 码本身：24 字符 base32 (避免 0/O/1/I/L) 仅大写字母+数字
    code: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    # 创建者（管理员 user_id）；当前 α 阶段所有用户都可生成（自用），生产阶段限 admin
    creator_user_id: Mapped[int] = mapped_column(ForeignKey("user_account.id", ondelete="SET NULL"))
    # Beta 默认档位（兑换后用户拿到的 tier 提升）
    granted_tier: Mapped[str] = mapped_column(String(16), default="pro")
    # 名额管控
    max_uses: Mapped[int] = mapped_column(Integer, default=10)
    used_count: Mapped[int] = mapped_column(Integer, default=0)
    # 失效时间（None = 永不过期）
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    # 撤销
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    revoked_reason: Mapped[str] = mapped_column(String(255), default="")
    # 备注（"同事XX-熟人圈"）
    note: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    uses: Mapped[list["InviteUse"]] = relationship(back_populates="invite", cascade="all, delete-orphan")


class InviteUse(Base):
    __tablename__ = "invite_use"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    invite_id: Mapped[int] = mapped_column(ForeignKey("invite_code.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user_account.id", ondelete="CASCADE"), index=True)
    used_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # 用户 IP / device_id（黑名单维度）
    ip: Mapped[str] = mapped_column(String(64), default="")
    device_id: Mapped[str] = mapped_column(String(64), default="")

    invite: Mapped[InviteCode] = relationship(back_populates="uses")


# ============================================================
# Beta 准入与黑名单
# ============================================================
class BetaAccess(Base):
    """用户通过 Beta 准入（已兑换邀请码）的访问记录。"""
    __tablename__ = "beta_access"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user_account.id", ondelete="CASCADE"), unique=True, index=True)
    invite_id: Mapped[int] = mapped_column(ForeignKey("invite_code.id", ondelete="SET NULL"))
    # α 五项指标验收时间戳
    alpha_crash_rate_ok: Mapped[bool] = mapped_column(Boolean, default=False)
    alpha_success_rate_ok: Mapped[bool] = mapped_column(Boolean, default=False)
    alpha_cost_deviation_ok: Mapped[bool] = mapped_column(Boolean, default=False)
    alpha_compliance_zero_bypass_ok: Mapped[bool] = mapped_column(Boolean, default=False)
    alpha_reconciliation_zero_error_ok: Mapped[bool] = mapped_column(Boolean, default=False)
    # 用户签署的 Beta 测试协议版本
    beta_agreement_version: Mapped[str] = mapped_column(String(16), default="")
    # 黑名单
    blacklisted: Mapped[bool] = mapped_column(Boolean, default=False)
    blacklist_reason: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


# ============================================================
# 反馈闭环
# ============================================================
class BetaFeedback(Base):
    __tablename__ = "beta_feedback"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user_account.id", ondelete="SET NULL"), index=True)
    category: Mapped[str] = mapped_column(String(32))   # "bug" / "performance" / "ui_ux" / "feature_request" / "compliance"
    severity: Mapped[str] = mapped_column(String(8))    # "P0" / "P1" / "P2" / "P3"
    title: Mapped[str] = mapped_column(String(255))
    body: Mapped[str] = mapped_column(Text)
    # 状态：open / triaged / in_progress / resolved / wontfix
    status: Mapped[str] = mapped_column(String(16), default="open")
    # 客户端版本 / OS / GPU 上下文
    client_version: Mapped[str] = mapped_column(String(32), default="0.3.0")
    os: Mapped[str] = mapped_column(String(64), default="")
    gpu: Mapped[str] = mapped_column(String(128), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


# ============================================================
# 邀请码生成器（密码学安全，base32 排除易混字符）
# ============================================================
_INVITE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # 32 字符，去除 0/1/I/L/O


def generate_invite_code(length: int = 16) -> str:
    """加密学安全邀请码生成。

    - 使用 secrets.choice 避免 PRNG 可预测
    - 长度 16 默认（可用空间 32^16 ≈ 1.2×10^24，碰撞概率可忽略）
    """
    return "".join(secrets.choice(_INVITE_ALPHABET) for _ in range(length))
