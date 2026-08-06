"""
Excutor 层（M3）：基于上游产物自动驱动下游能力节点。
  - image_executor：keyframes 步产物（含 image_prompt + reference_images）→ 自动调 ImageGen
  - video_executor：prompts 步产物 → 自动调 VideoGen
水印与审计复用合规骨架。
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional

from ai_platform_protocol import RouteMode, WatermarkLevel
from .capability import registry
from .compliance import WatermarkPipeline, audit_log
from .byok import resolve_byok_key
from .config import settings
from .project_store import ProjectStore

log = logging.getLogger("executor")


# ============================================================
# Image Executor（M3）
# ============================================================
async def execute_image_step(
    project_id: str,
    episode_index: int,
    route_mode: RouteMode = RouteMode.BYOK,
    watermark: WatermarkLevel = WatermarkLevel.STANDARD,
    byok_key_ref: Optional[str] = None,
    store: Optional[ProjectStore] = None,
) -> dict:
    """
    基于 keyframes 步产物自动调 ImageGen 节点生成关键帧图片。
    关键帧产物含 shots 列表，每项有 image_prompt / negative_prompt /
    reference_images / consistency_strategy。
    """
    store = store or ProjectStore(settings.sqlite_path)
    keyframes = await store.get_artifact(project_id, "keyframes", episode_index)
    if not keyframes:
        return {"status": "skipped", "reason": "no keyframes artifact"}

    node = registry.get("image_gen")
    if not node:
        return {"status": "failed", "error": "image_gen node not registered"}

    shots = keyframes["content"].get("shots", []) if isinstance(keyframes["content"], dict) else []
    if not shots:
        return {"status": "skipped", "reason": "keyframes.shots empty"}

    api_key = await resolve_byok_key(byok_key_ref) if route_mode == RouteMode.BYOK else settings.relay_auth_token
    WatermarkPipeline.guard(watermark, node.info.compliance)

    results = []
    for i, shot in enumerate(shots):
        import uuid as _uuid
        task_id = f"img-{_uuid.uuid4().hex[:12]}"
        params = {
            "prompt": shot.get("image_prompt", ""),
            "negative_prompt": shot.get("negative_prompt", ""),
            "n": 1,
            "size": "1024x1792",  # 短剧竖屏
            "reference_images": shot.get("reference_images", []),
            "consistency_strategy": shot.get("consistency_strategy", "ip_adapter_plus"),
        }
        try:
            raw = await node.execute(params, route_mode, watermark, api_key, task_id)
            # 水印与隐式标识（节点内已做）
            # 审计：复用合规骨架
            from .compliance import AuditRecord
            import datetime
            rec = AuditRecord(
                task_id=task_id,
                node_id="image_gen",
                compliance_level=node.info.compliance,
                route_mode=route_mode,
                watermark_level=watermark,
                asset_hashes=[s.get("image_prompt", "")[:50] for s in [shot]],
                auth_record_id="",
                operator="image_executor",
                occurred_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            )
            await audit_log.write(rec)
            results.append({
                "shot_index": shot.get("index", i + 1),
                "task_id": task_id,
                "status": "success",
                "images": raw.get("images", []),
                "consistency_strategy": params["consistency_strategy"],
            })
        except Exception as e:
            log.exception("image_executor shot %d failed", i)
            results.append({
                "shot_index": shot.get("index", i + 1),
                "status": "failed",
                "error": str(e),
            })

    # 持久化产物
    artifact = await store.upsert_artifact(
        project_id=project_id, step_name="keyframe_images", episode_index=episode_index,
        status="success" if all(r["status"] == "success" for r in results) else "failed",
        content={"shots": results}, task_id=batch_id(), model_id="image_gen",
    )
    return {"status": "success", "artifact_id": artifact["id"], "shots": results}


def batch_id() -> str:
    import uuid
    return f"batch-{uuid.uuid4().hex[:12]}"


# ============================================================
# Video Executor（M3）
# ============================================================
async def execute_video_step(
    project_id: str,
    episode_index: int,
    route_mode: RouteMode = RouteMode.BYOK,
    watermark: WatermarkLevel = WatermarkLevel.STANDARD,
    byok_key_ref: Optional[str] = None,
    store: Optional[ProjectStore] = None,
) -> dict:
    """基于 prompts 步产物自动调 VideoGen 节点。"""
    store = store or ProjectStore(settings.sqlite_path)
    prompts_artifact = await store.get_artifact(project_id, "prompts", episode_index)
    if not prompts_artifact:
        return {"status": "skipped", "reason": "no prompts artifact"}

    node = registry.get("video_gen")
    if not node:
        return {"status": "failed", "error": "video_gen node not registered"}

    prompts = prompts_artifact["content"].get("prompts", []) if isinstance(prompts_artifact["content"], dict) else []
    if not prompts:
        return {"status": "skipped", "reason": "prompts.prompts empty"}

    # 拿关键帧图作 image2video 的首帧
    keyframe_imgs = await store.get_artifact(project_id, "keyframe_images", episode_index)
    shot_images = (keyframe_imgs["content"].get("shots", []) if keyframe_imgs else [])

    api_key = await resolve_byok_key(byok_key_ref) if route_mode == RouteMode.BYOK else settings.relay_auth_token
    WatermarkPipeline.guard(watermark, node.info.compliance)

    results = []
    for i, p in enumerate(prompts):
        import uuid as _uuid
        task_id = f"vid-{_uuid.uuid4().hex[:12]}"
        params = {
            "prompt": p.get("prompt", ""),
            "duration_seconds": p.get("duration_seconds", 5),
            "aspect_ratio": "9:16",
        }
        # 绑定首帧图
        idx = p.get("shot_index", i + 1) - 1
        if idx < len(shot_images):
            imgs = shot_images[idx].get("images", [])
            if imgs and imgs[0].get("url"):
                params["image"] = imgs[0]["url"]

        try:
            raw = await node.execute(params, route_mode, watermark, api_key, task_id)
            from .compliance import AuditRecord
            import datetime
            rec = AuditRecord(
                task_id=task_id,
                node_id="video_gen",
                compliance_level=node.info.compliance,
                route_mode=route_mode,
                watermark_level=watermark,
                asset_hashes=[p.get("prompt", "")[:50]],
                auth_record_id="",
                operator="video_executor",
                occurred_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            )
            await audit_log.write(rec)
            results.append({
                "shot_index": p.get("shot_index", i + 1),
                "task_id": task_id,
                "status": "success",
                "videos": raw.get("videos", []),
            })
        except Exception as e:
            log.exception("video_executor shot %d failed", i)
            results.append({"shot_index": p.get("shot_index", i + 1), "status": "failed", "error": str(e)})

    artifact = await store.upsert_artifact(
        project_id=project_id, step_name="video_clips", episode_index=episode_index,
        status="success" if all(r["status"] == "success" for r in results) else "failed",
        content={"clips": results}, task_id=batch_id(), model_id="video_gen",
    )
    return {"status": "success", "artifact_id": artifact["id"], "clips": results}