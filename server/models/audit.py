"""审计与合规令牌。"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import String, DateTime, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class AuditRecord(Base):
    """Sidecar 上报的审计记录（GB 45438-2025 / V0.3 §1.2）。"""
    __tablename__ = "audit_record"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    task_id: Mapped[str] = mapped_column(String(64), index=True)
    node_id: Mapped[str] = mapped_column(String(32), index=True)
    user_id: Mapped[int] = mapped_column(default=0, index=True)
    compliance_level: Mapped[str] = mapped_column(String(8))
    route_mode: Mapped[str] = mapped_column(String(8))
    watermark_level: Mapped[str] = mapped_column(String(16))
    asset_hashes: Mapped[str] = mapped_column(Text, default="[]")  # JSON
    auth_record_id: Mapped[str] = mapped_column(String(64), default="")
    operator: Mapped[str] = mapped_column(String(64), default="")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)


class ComplianceToken(Base):
    """🔴 能力令牌发放记录（M0 演示）。"""
    __tablename__ = "compliance_token"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(index=True)
    node_id: Mapped[str] = mapped_column(String(32))
    jti: Mapped[str] = mapped_column(String(64), unique=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked: Mapped[bool] = mapped_column(default=False)
    purpose: Mapped[str] = mapped_column(String(255), default="")