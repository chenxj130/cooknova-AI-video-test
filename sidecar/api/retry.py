"""重试队列 API（M6 K08）。"""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional, Any

from ..core.retry_queue import retry_queue

router = APIRouter(prefix="/api/retry", tags=["retry"])


class EnqueueIn(BaseModel):
    node_id: str
    payload: dict
    route_mode: str
    watermark_level: str = "standard"
    byok_key_ref: Optional[str] = None
    compliance_token: Optional[str] = None
    last_error: str = ""


@router.post("")
async def enqueue(body: EnqueueIn) -> dict:
    retry_id = await retry_queue.enqueue(
        node_id=body.node_id, payload=body.payload, route_mode=body.route_mode,
        watermark_level=body.watermark_level, byok_key_ref=body.byok_key_ref,
        compliance_token=body.compliance_token, last_error=body.last_error,
    )
    return {"retry_id": retry_id}


@router.get("/stats")
async def stats() -> dict:
    return retry_queue.stats()


@router.get("")
async def list_items() -> dict:
    return {"items": retry_queue.list_items()}