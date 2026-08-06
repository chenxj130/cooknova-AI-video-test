"""
短剧流水线 API（M1）：
  - 触发整条 4 步流水线
  - 单步重跑（含级联失效）
  - 流水线状态概览
"""
from __future__ import annotations

import asyncio
import logging
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel

from ai_platform_protocol import RouteMode, WatermarkLevel
from ..core.config import settings
from ..core.orchestrator import get_orchestrator
from ..core.project_store import ProjectStore

log = logging.getLogger("pipeline_api")
router = APIRouter(prefix="/api/pipelines", tags=["pipeline"])


class RunIn(BaseModel):
    project_id: str
    route_mode: RouteMode = RouteMode.BYOK
    watermark_level: WatermarkLevel = WatermarkLevel.STANDARD
    byok_key_ref: Optional[str] = None
    episode_index: int = 0


class StepRunIn(BaseModel):
    project_id: str
    step_name: str
    route_mode: RouteMode = RouteMode.BYOK
    watermark_level: WatermarkLevel = WatermarkLevel.STANDARD
    byok_key_ref: Optional[str] = None
    episode_index: int = 0


# 进程内任务状态（M1 演示用；生产用 Celery）
_pipeline_runs: dict[str, dict] = {}


@router.post("/run")
async def run_pipeline(body: RunIn, background: BackgroundTasks) -> dict:
    if not await ProjectStore(settings.sqlite_path).get(body.project_id):
        raise HTTPException(404, "project not found")
    orch = get_orchestrator()
    run_id = f"run-{body.project_id}-{body.episode_index}"
    _pipeline_runs[run_id] = {"status": "running", "steps": {}}

    async def _bg():
        try:
            results = await orch.run_pipeline(
                body.project_id, body.route_mode, body.watermark_level,
                body.byok_key_ref, body.episode_index,
                on_step=lambda n, s: _set_step(run_id, n, s),
            )
            _pipeline_runs[run_id]["status"] = "success" if all(r.status == "success" for r in results) else "failed"
            _pipeline_runs[run_id]["results"] = [
                {"step": r.step_name, "status": r.status, "error": r.error} for r in results
            ]
        except Exception as e:
            log.exception("pipeline run failed")
            _pipeline_runs[run_id]["status"] = "failed"
            _pipeline_runs[run_id]["error"] = str(e)

    background.add_task(asyncio.create_task, _bg())
    return {"run_id": run_id, "status": "started"}


@router.post("/step")
async def run_step(body: StepRunIn) -> dict:
    if not await ProjectStore(settings.sqlite_path).get(body.project_id):
        raise HTTPException(404, "project not found")
    orch = get_orchestrator()
    if body.step_name not in orch.steps:
        raise HTTPException(404, f"step not found: {body.step_name}")
    result = await orch.run_step(
        body.project_id, body.step_name, body.route_mode,
        body.watermark_level, body.byok_key_ref, body.episode_index,
    )
    return {
        "step_name": result.step_name,
        "status": result.status,
        "artifact_id": result.artifact_id,
        "error": result.error,
    }


@router.get("/{run_id}")
async def get_run(run_id: str) -> dict:
    if run_id not in _pipeline_runs:
        raise HTTPException(404, "run not found")
    return _pipeline_runs[run_id]


def _set_step(run_id: str, name: str, status: str) -> None:
    _pipeline_runs.setdefault(run_id, {"steps": {}})["steps"][name] = status