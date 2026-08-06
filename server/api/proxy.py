"""
代理网关（代付通道）：用户提交任务不带 Key，服务端用平台 Key 转发。
🔴 能力强制走此通道（即便用户提供了 BYOK Key 也以代付路径记录审计）。
"""
from __future__ import annotations

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..core.config import settings
from ..core.security import decode_access_token

router = APIRouter(prefix="/api/proxy", tags=["proxy"])


class RelayIn(BaseModel):
    provider: str
    path: str
    payload: dict
    api_key: str  # M0 由客户端传入（生产应改由服务端 KMS 取）


@router.post("/relay")
async def relay(body: RelayIn, authorization: str | None = None) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "missing token")
    decode_access_token(authorization.removeprefix("Bearer "))
    if body.provider not in settings.relay_allowed_providers:
        raise HTTPException(400, f"provider {body.provider} not allowed")

    base = {
        "deepseek": "https://api.deepseek.com/v1",
        "kling":    "https://api.klingai.com/v1",
        "jimeng":   "https://ark.cn-beijing.volces.com/api/v3",
    }[body.provider]

    headers = {"Authorization": f"Bearer {body.api_key}", "Content-Type": "application/json"}
    async with httpx.AsyncClient(timeout=120) as client:
        r = await client.post(f"{base}{body.path}", json=body.payload, headers=headers)
        r.raise_for_status()
        return r.json()