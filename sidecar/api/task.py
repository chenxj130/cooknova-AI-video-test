"""
任务路由：提交 / 查询 / 列表 / 取消 / SSE 进度订阅。
"""
from __future__ import annotations

import asyncio
import json
import uuid
from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ai_platform_protocol import (
    ComplianceLevel, RouteMode, Task, TaskStatus, WatermarkLevel,
)
from ..core.capability import registry
from ..core.route import decide_route
from ..core.task_queue import TaskEnvelope, task_queue

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


class SubmitIn(BaseModel):
    node_id: str
    params: dict
    route_mode: RouteMode
    watermark_level: WatermarkLevel = WatermarkLevel.STANDARD
    byok_key_ref: Optional[str] = None
    compliance_token: Optional[str] = None
    operator: str = "local-user"
    priority: int = 5
    timeout_seconds: int = 600


class SubmitOut(BaseModel):
    task: Task


@router.post("", response_model=SubmitOut)
async def submit(payload: SubmitIn) -> SubmitOut:
    node = registry.get(payload.node_id)
    if not node:
        raise HTTPException(404, f"node not found: {payload.node_id}")

    # 合规前置：🔴 节点必须带令牌
    if node.info.compliance == ComplianceLevel.RED and not payload.compliance_token:
        raise HTTPException(403, f"🔴 能力 {payload.node_id} 必须签署协议并提供 compliance_token")

    route = decide_route(payload.route_mode, {
        "byok": node.info.supports_byok, "relay": node.info.supports_relay,
    })
    env = TaskEnvelope(
        task_id=str(uuid.uuid4()),
        node_id=payload.node_id, params=payload.params,
        route_mode=route, watermark_level=payload.watermark_level,
        byok_key_ref=payload.byok_key_ref,
        compliance_token=payload.compliance_token,
        operator=payload.operator, priority=payload.priority,
        timeout_seconds=payload.timeout_seconds,
    )
    task = await task_queue.submit(env)
    return SubmitOut(task=task)


@router.get("/{task_id}", response_model=Task)
async def get_task(task_id: str) -> Task:
    t = task_queue.get(task_id)
    if not t:
        raise HTTPException(404, "task not found")
    return t


@router.get("", response_model=list[Task])
async def list_tasks(status: Optional[TaskStatus] = None, limit: int = 50) -> list[Task]:
    return task_queue.list(limit=limit, status=status)


@router.post("/{task_id}/cancel")
async def cancel(task_id: str) -> dict:
    ok = await task_queue.cancel(task_id)
    if not ok:
        raise HTTPException(409, "task not cancellable")
    return {"task_id": task_id, "canceled": True}


@router.get("/{task_id}/events")
async def events(task_id: str) -> StreamingResponse:
    """SSE 进度流。"""
    queue = await task_queue.subscribe(task_id)

    async def gen():
        # 先发一次当前快照
        t = task_queue.get(task_id)
        if t:
            yield f"data: {t.model_dump_json()}\n\n"
        while True:
            try:
                t = await asyncio.wait_for(queue.get(), timeout=15)
                yield f"data: {t.model_dump_json()}\n\n"
                if t.status in {TaskStatus.SUCCESS, TaskStatus.FAILED, TaskStatus.CANCELED}:
                    break
            except asyncio.TimeoutError:
                yield ":\n\n"  # keep-alive

    return StreamingResponse(gen(), media_type="text/event-stream")