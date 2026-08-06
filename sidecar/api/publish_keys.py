"""多平台发布 Key 管理 API（M5.5 K04）。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..core.byok import SUPPORTED_PUBLISH_PROVIDERS, store_publish_key

router = APIRouter(prefix="/api/publish-keys", tags=["publish-keys"])


class StoreIn(BaseModel):
    provider: str
    api_key: str


class StoreOut(BaseModel):
    publish_key_ref: str
    provider: str


@router.post("", response_model=StoreOut)
async def store(payload: StoreIn) -> StoreOut:
    if payload.provider not in SUPPORTED_PUBLISH_PROVIDERS:
        raise HTTPException(400, f"unsupported provider: {payload.provider}；supported={SUPPORTED_PUBLISH_PROVIDERS}")
    ref = await store_publish_key(payload.provider, payload.api_key)
    return StoreOut(publish_key_ref=ref, provider=payload.provider)


@router.get("/providers")
async def providers() -> dict:
    return {"supported_providers": list(SUPPORTED_PUBLISH_PROVIDERS)}