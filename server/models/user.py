"""用户与钱包账户。"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import String, Integer, ForeignKey, DateTime, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.db import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "user_account"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(64), default="")
    # M5 商业化字段
    tier: Mapped[str] = mapped_column(String(16), default="free")  # free/pro/enterprise
    compute_points_balance: Mapped[int] = mapped_column(Integer, default=0)
    # 灰度（V0.3 R5）：按 user_id 分批
    rollout_bucket: Mapped[str] = mapped_column(String(16), default="control")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    wallet: Mapped["WalletAccount"] = relationship(back_populates="user", uselist=False)
    provider_keys: Mapped[list["ProviderKey"]] = relationship(back_populates="user")


class WalletAccount(Base):
    __tablename__ = "wallet_account"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user_account.id", ondelete="CASCADE"), unique=True)
    balance_cny: Mapped[float] = mapped_column(Numeric(12, 2), default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    user: Mapped[User] = relationship(back_populates="wallet")
    txns: Mapped[list["WalletTxn"]] = relationship(back_populates="account")


class WalletTxn(Base):
    __tablename__ = "wallet_txn"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("wallet_account.id", ondelete="CASCADE"))
    direction: Mapped[str] = mapped_column(String(8))   # "in" / "out"
    amount_cny: Mapped[float] = mapped_column(Numeric(12, 2))
    reason: Mapped[str] = mapped_column(String(64))
    task_id: Mapped[str] = mapped_column(String(64), default="")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    account: Mapped[WalletAccount] = relationship(back_populates="txns")