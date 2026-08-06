"""项目域路由（M1）。"""
from __future__ import annotations

import json
from typing import Any, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..core.project_store import Project, ProjectStore, _now, _new_id
from ..core.config import settings

router = APIRouter(prefix="/api/projects", tags=["projects"])

_store = ProjectStore(settings.sqlite_path)


class ProjectIn(BaseModel):
    title: str
    content_scheme: str = "AI短剧"
    target_episodes: int = 200
    aspect_ratio: str = "竖屏 9:16"
    language: str = "简体中文"
    style: str = "仿真人剧"
    text_model: str = "deepseek-v4-flash"
    image_model: str = "本地模型(不消耗云端算力)"
    image_resolution: str = "3840x2160"
    video_model: str = "本地模型(不消耗云端算力)"
    video_resolution: str = "480p"


class ProjectPatch(BaseModel):
    title: Optional[str] = None
    content_scheme: Optional[str] = None
    target_episodes: Optional[int] = None
    aspect_ratio: Optional[str] = None
    language: Optional[str] = None
    style: Optional[str] = None
    text_model: Optional[str] = None
    image_model: Optional[str] = None
    image_resolution: Optional[str] = None
    video_model: Optional[str] = None
    video_resolution: Optional[str] = None


class BibleIn(BaseModel):
    content: dict[str, Any]


class ArtifactOut(BaseModel):
    id: str
    project_id: str
    episode_index: int
    step_name: str
    status: str
    content: dict[str, Any]
    task_id: Optional[str] = None
    model_id: Optional[str] = None
    created_at: str
    updated_at: str


def _to_dict(p: Project) -> dict:
    return p.to_row()


@router.post("", response_model=Project, status_code=201)
async def create_project(body: ProjectIn) -> Project:
    p = Project(**body.model_dump())
    p.id = _new_id()
    p.created_at = p.updated_at = _now()
    return await _store.create(p)


@router.get("", response_model=list[Project])
async def list_projects(limit: int = 50) -> list[Project]:
    return await _store.list(limit)


@router.get("/{pid}", response_model=Project)
async def get_project(pid: str) -> Project:
    p = await _store.get(pid)
    if not p:
        raise HTTPException(404, "project not found")
    return p


@router.patch("/{pid}", response_model=Project)
async def update_project(pid: str, body: ProjectPatch) -> Project:
    p = await _store.update(pid, **{k: v for k, v in body.model_dump().items() if v is not None})
    if not p:
        raise HTTPException(404, "project not found")
    return p


@router.delete("/{pid}")
async def delete_project(pid: str) -> dict:
    ok = await _store.delete(pid)
    return {"deleted": ok}


@router.get("/{pid}/bible")
async def get_bible(pid: str) -> dict:
    await _store.get(pid) or (_ for _ in ()).throw(HTTPException(404, "project not found"))
    return (_store.get_bible(pid)).__dict__


@router.put("/{pid}/bible")
async def set_bible(pid: str, body: BibleIn) -> dict:
    if not await _store.get(pid):
        raise HTTPException(404, "project not found")
    bb = await _store.set_bible(pid, body.content)
    return bb.__dict__


@router.get("/{pid}/artifacts", response_model=list[ArtifactOut])
async def list_artifacts(pid: str) -> list[dict]:
    return await _store.list_artifacts(pid)


@router.get("/{pid}/artifacts/{step_name}")
async def get_artifact(pid: str, step_name: str, episode_index: int = 0) -> dict:
    a = await _store.get_artifact(pid, step_name, episode_index)
    if not a:
        raise HTTPException(404, "artifact not found")
    return a