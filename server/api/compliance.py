"""合规中心：审计上报聚合 / 开关下发 / 令牌签发。"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..core.compliance import issue_compliance_token
from ..core.db import get_db
from ..models import AuditRecord, ComplianceToken, FeatureFlag
from ..core.security import decode_access_token

router = APIRouter(prefix="/api/compliance", tags=["compliance"])


class AuditBatchIn(BaseModel):
    records: list[dict[str, Any]]


class FlagItem(BaseModel):
    node_id: str
    enabled: bool
    reason: str = ""
    version_constraint: str = ""
    region_constraint: list[str] = []


class FlagsResponse(BaseModel):
    flags: list[FlagItem]


def _check_sidecar(x_sidecar_token: str | None = Header(default=None)) -> None:
    if x_sidecar_token != settings.sidecar_shared_secret:
        raise HTTPException(403, "sidecar auth required")


# K07（M5.5）：远程灰度分桶下发
# 服务端配置 user_id → bucket 映射，下发到 Sidecar，Sidecar 用此覆盖本地默认策略
_ACTIVE_ROLLOUT_OVERRIDES: dict[str, str] = {}  # user_id_or_range -> bucket


class RolloutOverrideIn(BaseModel):
    user_id: str
    bucket: str  # "control" / "experimental" / "full"


class RolloutConfigOut(BaseModel):
    defaults: dict[str, float]  # 默认桶比例
    overrides: dict[str, str]   # user_id -> bucket
    min_version: str


@router.post("/rollout/override")
async def set_rollout_override(body: RolloutOverrideIn) -> dict:
    _ACTIVE_ROLLOUT_OVERRIDES[body.user_id] = body.bucket
    return {"ok": True, "user_id": body.user_id, "bucket": body.bucket}


@router.delete("/rollout/override/{user_id}")
async def delete_rollout_override(user_id: str) -> dict:
    _ACTIVE_ROLLOUT_OVERRIDES.pop(user_id, None)
    return {"ok": True}


@router.get("/rollout/config", response_model=RolloutConfigOut)
async def get_rollout_config() -> RolloutConfigOut:
    """Sidecar 启动时拉取 + 心跳增量同步。"""
    return RolloutConfigOut(
        defaults={"control": 0.5, "experimental": 0.3, "full": 0.2},
        overrides=dict(_ACTIVE_ROLLOUT_OVERRIDES),
        min_version="0.3.0",
    )


@router.post("/audit/batch")
async def audit_batch(body: AuditBatchIn, _: None = Depends(_check_sidecar),
                      db: AsyncSession = Depends(get_db)) -> dict:
    """Sidecar 周期上报审计。本端做去重入库 + 长期留存（≥6 个月）。"""
    inserted = 0
    for r in body.records:
        rec = AuditRecord(
            task_id=r["task_id"], node_id=r["node_id"],
            compliance_level=r["compliance_level"],
            route_mode=r["route_mode"], watermark_level=r["watermark_level"],
            asset_hashes=r.get("asset_hashes", "[]"),
            auth_record_id=r.get("auth_record_id") or "",
            operator=r.get("operator", ""),
            occurred_at=r.get("occurred_at") or datetime.now(timezone.utc).isoformat(),
        )
        db.add(rec); inserted += 1
    await db.commit()
    return {"inserted": inserted}


@router.get("/flags", response_model=FlagsResponse)
async def get_flags(version: str = "0.0.0", region: str = "CN",
                    db: AsyncSession = Depends(get_db)) -> FlagsResponse:
    rows = (await db.execute(select(FeatureFlag))).scalars().all()
    out = []
    for f in rows:
        if f.version_constraint and not _version_ok(version, f.version_constraint):
            continue
        regions = f.region_constraint
        if isinstance(regions, str):
            import json
            regions = json.loads(regions) if regions else []
        if regions and region not in regions:
            continue
        out.append(FlagItem(node_id=f.node_id, enabled=f.enabled,
                            reason=f.reason, version_constraint=f.version_constraint,
                            region_constraint=regions))
    return FlagsResponse(flags=out)


def _version_ok(client: str, constraint: str) -> bool:
    """约束格式如 '>=0.3.0,<1.0.0'。"""
    try:
        from packaging.specifiers import SpecifierSet
        from packaging.version import Version
        return Version(client) in SpecifierSet(constraint)
    except Exception:
        return True


class TokenIn(BaseModel):
    node_id: str
    purpose: str = ""


@router.post("/token")
async def issue_token(body: TokenIn, authorization: str | None = Header(default=None),
                      db: AsyncSession = Depends(get_db)) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "missing token")
    payload = decode_access_token(authorization.removeprefix("Bearer "))
    user_id = int(payload["sub"])
    token = issue_compliance_token(str(user_id), body.node_id)
    db.add(ComplianceToken(
        user_id=user_id, node_id=body.node_id, jti=token[-32:],
        expires_at=datetime.fromtimestamp(int(payload.get("exp", 0)) or
                                          (datetime.now(timezone.utc).timestamp() + 1800),
                                          tz=timezone.utc),
        purpose=body.purpose,
    ))
    await db.commit()
    return {"compliance_token": token, "ttl_minutes": 30}