"""
合规骨架路由：
  - GET  /api/compliance/watermark-policy  当前水印档位策略（前端"模型价格"旁显示）
  - GET  /api/compliance/flags            本地开关快照
  - POST /api/compliance/audit/replay     本地审计查询（前端"云端任务"页过滤）
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException
import aiosqlite

from ai_platform_protocol import FeatureFlag, WatermarkLevel
from ..core.compliance import feature_flags
from ..core.config import settings

router = APIRouter(prefix="/api/compliance", tags=["compliance"])


@router.get("/watermark-policy")
async def watermark_policy() -> dict:
    return {
        "levels": [
            {"key": WatermarkLevel.STANDARD.value, "label": "标准（含显式标识，免费）",
             "compliance_apply": ["green", "yellow", "red"]},
            {"key": WatermarkLevel.LIGHT.value, "label": "弱化（付费·轻）",
             "compliance_apply": ["green", "yellow"]},
            {"key": WatermarkLevel.CLEAN.value, "label": "无显式（付费·净，仅🟢🟡，走第九条通道）",
             "compliance_apply": ["green", "yellow"]},
        ],
        "rule": "🔴 能力任何档位永久显式；隐式标识（GB 45438-2025）所有档位永留",
    }


@router.get("/flags", response_model=list[FeatureFlag])
async def flags() -> list[FeatureFlag]:
    return list(feature_flags._flags.values())


@router.get("/audit/recent")
async def audit_recent(limit: int = 50) -> list[dict]:
    async with aiosqlite.connect(settings.sqlite_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,),
        ) as cur:
            rows = await cur.fetchall()
    return [dict(r) for r in rows]