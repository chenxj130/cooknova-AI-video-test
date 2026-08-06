"""价格中心：模型单价热下发（M0 仅内存数据；M1 改 DB + 管理端）。"""
from __future__ import annotations

from datetime import datetime, timezone
from fastapi import APIRouter

router = APIRouter(prefix="/api/pricing", tags=["pricing"])


# 2026-08 快照 — 与 sidecar/core/compliance.py / nodes/* 保持一致；生产对接运维后台
PRICING = {
    "text_gen": [
        {"provider": "deepseek", "model": "deepseek-v4-flash",
         "unit": "1M_tokens", "input_cny": 1.0, "output_cny": 3.0, "currency": "CNY"},
    ],
    "image_gen": [
        {"provider": "jimeng", "model": "seedream-5-pro",
         "unit": "image", "price_cny": 0.12, "currency": "CNY"},
        {"provider": "kling", "model": "kling-3.0-std",
         "unit": "second", "price_cny": 0.65, "currency": "CNY"},
    ],
}


@router.get("")
async def pricing() -> dict:
    return {
        "version": 1,
        "issued_at": datetime.now(timezone.utc).isoformat(),
        "items": PRICING,
    }