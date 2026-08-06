"""
Publish 节点（M5）：多平台发布。
支持抖音 / 快手 / 视频号 三个平台 Adapter（M5 mock）。
策略：异步任务（视频上传通常 30s-5min）+ 回调状态。
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass
from typing import Any

from ai_platform_protocol import (
    ComplianceLevel, NodeInfo, RouteMode, WatermarkLevel,
)
from ..core.capability import CapabilityNode, CostEstimate, ProviderAdapter, registry

log = logging.getLogger("node.publish")


@dataclass
class PublishTask:
    """多平台发布的统一任务模型（M5）。"""
    task_id: str
    platform: str
    video_url: str
    title: str
    description: str
    tags: list[str]
    scheduled_at: str | None = None
    status: str = "pending"   # pending / uploading / reviewing / published / failed
    platform_video_id: str = ""
    error: str = ""
    submitted_at: float = 0.0
    finished_at: float = 0.0


class DouyinAdapter(ProviderAdapter):
    """抖音开放平台 Adapter（M5 mock）。生产对接 douyin open API。"""
    def __init__(self):
        super().__init__(name="douyin", api_base="https://open.douyin.com")

    async def invoke(self, payload: dict, api_key: str, *, timeout: int = 60) -> dict:
        # Mock：直接返回成功，模拟平台 video_id
        return {
            "platform": "douyin",
            "platform_video_id": f"dy-{uuid.uuid4().hex[:12]}",
            "status": "published",
            "url": f"https://www.douyin.com/video/{uuid.uuid4().hex[:12]}",
        }


class KuaishouAdapter(ProviderAdapter):
    """快手开放平台 Adapter（M5 mock）。"""
    def __init__(self):
        super().__init__(name="kuaishou", api_base="https://open.kuaishou.com")

    async def invoke(self, payload: dict, api_key: str, *, timeout: int = 60) -> dict:
        return {
            "platform": "kuaishou",
            "platform_video_id": f"ks-{uuid.uuid4().hex[:12]}",
            "status": "published",
            "url": f"https://www.kuaishou.com/short-video/{uuid.uuid4().hex[:12]}",
        }


class WechatAdapter(ProviderAdapter):
    """微信视频号 Adapter（M5 mock）。"""
    def __init__(self):
        super().__init__(name="wechat", api_base="https://api.weixin.qq.com")

    async def invoke(self, payload: dict, api_key: str, *, timeout: int = 60) -> dict:
        return {
            "platform": "wechat",
            "platform_video_id": f"wx-{uuid.uuid4().hex[:12]}",
            "status": "published",
            "url": f"https://channels.weixin.qq.com/video/{uuid.uuid4().hex[:12]}",
        }


PLATFORM_REGISTRY = {
    "douyin": DouyinAdapter(),
    "kuaishou": KuaishouAdapter(),
    "wechat": WechatAdapter(),
}


class PublishNode(CapabilityNode):
    info = NodeInfo(
        node_id="publish", title="多平台发布",
        compliance=ComplianceLevel.GREEN,
        supports_byok=True,  # 用户可自配平台开放平台 Key
        supports_relay=False,
        requires_token=False,
        description="一键发布到抖音/快手/视频号（M5 mock；生产对接各平台开放平台）",
    )

    @staticmethod
    async def execute_single(platform: str, payload: dict, api_key: str) -> dict:
        if platform not in PLATFORM_REGISTRY:
            return {"platform": platform, "status": "failed", "error": f"unsupported platform: {platform}"}
        if not api_key:
            # K04：未配置 Key 时显式提示，避免静默失败
            return {
                "platform": platform, "status": "failed",
                "error": f"未配置 {platform} 平台 Key；请到设置→多平台 Key 录入",
            }
        try:
            return await PLATFORM_REGISTRY[platform].invoke(payload, api_key)
        except Exception as e:
            log.exception("publish %s failed", platform)
            return {"platform": platform, "status": "failed", "error": str(e)}

    async def estimate_cost(self, params: dict) -> CostEstimate:
        platforms = params.get("platforms", [])
        return CostEstimate(provider="multi-platform", model="publish",
                           unit_price=0.0, unit="platform",
                           estimated=0.0, currency="CNY")

    async def execute(self, params: dict, route_mode: RouteMode,
                      watermark: WatermarkLevel, api_key: str, task_id: str) -> dict:
        platforms = params.get("platforms", ["douyin"])
        video_url = params.get("video_url", "")
        title = params.get("title", "")
        description = params.get("description", "")
        tags = params.get("tags", [])
        publish_keys = params.get("publish_keys", {})  # K04：{"douyin":"ref:xxx", ...}

        # K04：解析各平台的 Key
        from ..core.byok import resolve_publish_key
        platform_keys = {}
        for p in platforms:
            ref = publish_keys.get(p)
            try:
                platform_keys[p] = await resolve_publish_key(p, ref) if ref else ""
            except PermissionError as e:
                platform_keys[p] = ""
                log.warning("publish key resolve failed for %s: %s", p, e)

        results = []
        for p in platforms:
            payload = {
                "video_url": video_url, "title": title,
                "description": description, "tags": tags,
            }
            results.append(await self.execute_single(p, payload, platform_keys.get(p, "")))

        success = all(r["status"] == "published" for r in results)
        any_attempted = any(r["status"] in ("published", "failed") for r in results)
        return {
            "platforms": platforms,
            "results": results,
            "status": "success" if success else ("failed" if not any_attempted else "partial"),
            "key_missing_platforms": [p for p in platforms if not platform_keys.get(p)],
        }


def register() -> None:
    registry.register(PublishNode())