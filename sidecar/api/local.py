"""本地运行时 API（M4）：硬件探测 + 能力矩阵。"""
from __future__ import annotations

from fastapi import APIRouter

from ..core.local_runtime import LocalRuntime

router = APIRouter(prefix="/api/local", tags=["local"])


@router.get("/probe")
async def probe(force: bool = False) -> dict:
    return LocalRuntime.instance().snapshot()