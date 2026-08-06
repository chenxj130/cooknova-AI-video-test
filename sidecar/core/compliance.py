"""
合规骨架（Q5 合规架构的 Sidecar 实现）。
三道防线在 Sidecar 层的具体落点：
  事前：🔴 节点 require_token() 校验
  事中：审计 + 水印管线强制插入
  事后：审计记录本地落盘 + 上报云端
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import httpx

from ai_platform_protocol import (
    AuditRecord,
    ComplianceLevel,
    FeatureFlag,
    RouteMode,
    WatermarkLevel,
)
from .config import settings

log = logging.getLogger("compliance")


# ============================================================
# 1) 审计日志（本地 SQLite + 上报云端）
# ============================================================
class AuditLog:
    """本地审计日志：Sidecar 不依赖云端即可落地合规证据；后台任务周期上报。"""

    def __init__(self, sqlite_path: Path):
        self._path = sqlite_path
        self._lock = asyncio.Lock()
        self._init_lock = asyncio.Lock()
        self._initialized = False

    async def init(self) -> None:
        async with self._init_lock:
            if self._initialized:
                return
            import aiosqlite
            async with aiosqlite.connect(self._path) as db:
                await db.execute("""
                    CREATE TABLE IF NOT EXISTS audit_log (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        task_id TEXT NOT NULL,
                        node_id TEXT NOT NULL,
                        compliance_level TEXT NOT NULL,
                        route_mode TEXT NOT NULL,
                        watermark_level TEXT NOT NULL,
                        asset_hashes TEXT NOT NULL,
                        auth_record_id TEXT,
                        operator TEXT NOT NULL,
                        occurred_at TEXT NOT NULL,
                        uploaded INTEGER DEFAULT 0
                    )
                """)
                await db.execute("CREATE INDEX IF NOT EXISTS idx_audit_task ON audit_log(task_id)")
                await db.commit()
            self._initialized = True

    @staticmethod
    def hash_bytes(data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()

    async def write(self, rec: AuditRecord) -> None:
        await self.init()
        async with self._lock:
            import aiosqlite
            async with aiosqlite.connect(self._path) as db:
                await db.execute(
                    """INSERT INTO audit_log
                       (task_id, node_id, compliance_level, route_mode, watermark_level,
                        asset_hashes, auth_record_id, operator, occurred_at)
                       VALUES (?,?,?,?,?,?,?,?,?)""",
                    (
                        rec.task_id, rec.node_id, rec.compliance_level.value,
                        rec.route_mode.value, rec.watermark_level.value,
                        json.dumps(rec.asset_hashes), rec.auth_record_id,
                        rec.operator, rec.occurred_at,
                    ),
                )
                await db.commit()
        log.info("audit written task=%s node=%s level=%s", rec.task_id, rec.node_id, rec.compliance_level.value)

    async def upload_pending(self) -> int:
        """上报云端合规中心。返回成功条数；失败留待下次。"""
        if not settings.audit_upload_to_server:
            return 0
        await self.init()
        import aiosqlite
        sent = 0
        async with aiosqlite.connect(self._path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM audit_log WHERE uploaded=0 LIMIT 100") as cur:
                rows = await cur.fetchall()
            if not rows:
                return 0
            payload = [dict(r) for r in rows]
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.post(
                    f"{settings.relay_server_url}/api/compliance/audit/batch",
                    json={"records": payload},
                    headers={"X-Sidecar-Token": settings.relay_auth_token},
                )
                r.raise_for_status()
            async with aiosqlite.connect(self._path) as db:
                ids = [r["id"] for r in rows]
                qmarks = ",".join("?" * len(ids))
                await db.execute(f"UPDATE audit_log SET uploaded=1 WHERE id IN ({qmarks})", ids)
                await db.commit()
                sent = len(ids)
        except Exception as e:
            log.warning("audit upload failed: %s", e)
        return sent

    async def cleanup_old(self) -> int:
        """按 retention 清理本地已上传的记录。"""
        await self.init()
        cutoff = (datetime.now(timezone.utc) - timedelta(days=settings.audit_local_retention_days)).isoformat()
        import aiosqlite
        async with aiosqlite.connect(self._path) as db:
            cur = await db.execute("DELETE FROM audit_log WHERE uploaded=1 AND occurred_at < ?", (cutoff,))
            await db.commit()
            return cur.rowcount or 0


# ============================================================
# 2) 远程开关（Feature Flags）
# ============================================================
class FeatureFlagsStore:
    """云端下发 + 本地缓存。启动拉取 + 心跳增量。"""

    def __init__(self) -> None:
        self._flags: dict[str, FeatureFlag] = {}
        self._lock = asyncio.Lock()
        self._last_sync: Optional[datetime] = None

    async def load_from_server(self) -> None:
        try:
            async with httpx.AsyncClient(timeout=8) as client:
                r = await client.get(
                    f"{settings.relay_server_url}/api/compliance/flags",
                    params={"version": settings.client_version, "region": settings.client_region},
                    headers={"X-Sidecar-Token": settings.relay_auth_token},
                )
                r.raise_for_status()
                data = r.json()
        except Exception as e:
            log.warning("flags load failed (using local cache): %s", e)
            return
        async with self._lock:
            self._flags = {f["node_id"]: FeatureFlag(**f) for f in data.get("flags", [])}
            self._last_sync = datetime.now(timezone.utc)
        log.info("feature flags synced: %d", len(self._flags))

    def is_enabled(self, node_id: str) -> tuple[bool, str]:
        f = self._flags.get(node_id)
        if not f:
            return True, ""  # 默认放行（白名单缺省）
        return f.enabled, f.reason

    async def start_background_sync(self) -> None:
        async def loop():
            while True:
                await self.load_from_server()
                await asyncio.sleep(settings.feature_flags_sync_interval_seconds)
        asyncio.create_task(loop())


# ============================================================
# 3) 水印管线（末端强制，🔴/🟡 不可跳过）
# ============================================================
class WatermarkPipeline:
    """
    对应 V0.3 第 1 章水印策略：
      - free/standard：标准显式水印 + 隐式（C2PA-like 元数据）
      - light：弱化显式 + 完整隐式
      - clean：无显式（仅 🟢🟡），隐式永留
    🔴 能力：拒绝 clean 档，强制 STANDARD。
    M0 实现：文本结果末尾追加 [AI生成] 标记；图像产出可走 image pipeline（留接口，M2 完善 PIL 渲染）。
    """

    @staticmethod
    def guard(level: WatermarkLevel, compliance: ComplianceLevel) -> WatermarkLevel:
        if compliance == ComplianceLevel.RED and level == WatermarkLevel.CLEAN:
            raise PermissionError("🔴 能力不适用第九条豁免，输出必须保留显式标识")
        return level

    @staticmethod
    def apply_text(content: str, level: WatermarkLevel, node_id: str) -> str:
        suffix_map = {
            WatermarkLevel.STANDARD: "\n\n【AI生成·本平台出品】",
            WatermarkLevel.LIGHT: "\n\n·AI生成·",
            WatermarkLevel.CLEAN: "",  # 仍由调用方在元数据写入
        }
        s = suffix_map[level]
        if not s:
            return content
        return content + s

    @staticmethod
    def build_implicit_metadata(
        task_id: str, node_id: str, level: WatermarkLevel,
        route_mode: RouteMode, compliance: ComplianceLevel, extra: Optional[dict] = None,
    ) -> dict:
        """隐式标识：必填且不可移除（V0.3 隐式标识永留）。"""
        md = {
            "ai_generated": True,
            "task_id": task_id,
            "node_id": node_id,
            "watermark_level": level.value,
            "route_mode": route_mode.value,
            "compliance": compliance.value,
            "provider_legal_name": "ai-platform-mvp",
            "issued_at": datetime.now(timezone.utc).isoformat(),
            "standard": "GB 45438-2025-compatible",
        }
        if extra:
            md.update(extra)
        return md


# ============================================================
# 4) 合规令牌校验（🔴 能力）—— 仅校验签名与到期，原文由云端签发
# ============================================================
class ComplianceTokenGuard:
    """
    合规令牌校验（🔴 能力）。
    安全审计 C-6 (2026-08-06)：已从"结构校验"升级为完整 JWT 签名校验 + iss/exp/node_id 多维校验。
    密钥由环境变量 AI_COMPLIANCE_TOKEN_SECRET 注入；空值时 fail-closed（拒绝所有 🔴 能力调用）。
    """

    @staticmethod
    def verify(token: Optional[str], node_id: str, level: ComplianceLevel) -> None:
        if level != ComplianceLevel.RED:
            return
        if not token:
            raise PermissionError(f"🔴 能力 {node_id} 需签署协议并申请合规令牌")
        secret = settings.compliance_token_secret
        if not secret:
            raise PermissionError(
                "🔴 能力合规令牌密钥未配置（AI_COMPLIANCE_TOKEN_SECRET 缺失）。"
                "请联系管理员分发。"
            )
        try:
            import jwt as _jwt
            payload = _jwt.decode(
                token, secret, algorithms=[settings.compliance_token_alg or "HS256"],
                options={"require": ["exp", "iat", "sub", "iss", "node_id", "scope"]},
            )
        except _jwt.ExpiredSignatureError:
            raise PermissionError("合规令牌已过期")
        except _jwt.InvalidTokenError as e:
            raise PermissionError(f"合规令牌签名/格式非法：{e}")
        if payload.get("iss") != "ai-server":
            raise PermissionError("合规令牌 issuer 非法")
        if payload.get("scope") != "compliance":
            raise PermissionError("合规令牌 scope 非法")
        if payload.get("node_id") != node_id:
            raise PermissionError(
                f"合规令牌与节点 {node_id} 不匹配（实际 {payload.get('node_id')}）"
            )


audit_log = AuditLog(settings.sqlite_path)
feature_flags = FeatureFlagsStore()
watermark_pipeline = WatermarkPipeline()