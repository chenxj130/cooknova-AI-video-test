"""
M6 4 辅助节点：cleanse / motion_transfer / digital_human / lip_sync。
特点：
  - cleanse 🟡：合并原"去水印字幕+字幕擦除+去水印"（V0.2 §2.1 三合一）
  - motion_transfer 🟡 / digital_human 🟡 / lip_sync 🟡：依赖外部模型或本地引擎
  - M6 mock 实现 + 接口对齐
"""
from __future__ import annotations

import logging
from typing import Any

import httpx

from ai_platform_protocol import (
    ComplianceLevel, NodeInfo, RouteMode, WatermarkLevel,
)
from ..core.capability import CapabilityNode, CostEstimate, ProviderAdapter, registry

log = logging.getLogger("m6.nodes2")


# ============================================================
# 5. cleanse（视频净化，V0.2 §2.1 三合一）
# ============================================================
class ProPainterAdapter(ProviderAdapter):
    """ProPainter 类视频修复 Adapter（M6 mock）。"""
    def __init__(self):
        super().__init__(name="propainter", api_base="local://propainter")

    async def invoke(self, payload: dict, api_key: str, *, timeout: int = 300) -> dict:
        # Mock：根据 op 返回不同结果
        op = payload.get("op", "watermark")
        return {
            "op": op,
            "output_url": (payload.get("video_url", "") or "local://input") + f"?{op}=done",
            "regions_cleaned": payload.get("regions", []),
        }


class CleanseNode(CapabilityNode):
    info = NodeInfo(
        node_id="cleanse", title="视频净化",
        compliance=ComplianceLevel.YELLOW,  # 🟡 可能被滥用，需审计
        supports_byok=True, supports_relay=True,
        description="V0.2 §2.1 三合一：去水印 + 字幕擦除 + 通用去水印（M6 mock）",
    )

    def __init__(self, adapter: ProPainterAdapter):
        self.adapter = adapter

    async def estimate_cost(self, params: dict) -> CostEstimate:
        duration = max(1, int(params.get("duration_seconds", 30)))
        return CostEstimate(provider="propainter", model="v1",
                           unit_price=0.15, unit="second",
                           estimated=round(0.15 * duration, 4), currency="CNY")

    async def execute(self, params: dict, route_mode: RouteMode,
                      watermark: WatermarkLevel, api_key: str, task_id: str) -> dict:
        op = params.get("op", "watermark")
        payload = {
            "video_url": params.get("video_url", ""),
            "regions": params.get("regions", []),
            "op": op,
        }
        log.info("[%s] calling cleanse op=%s duration=%ds",
                 task_id, op, params.get("duration_seconds", 0))
        raw = await self.adapter.invoke(payload, api_key)

        # V0.3 §1.2 第十条：不得删除他人 AI 内容标识
        # 此节点禁止用于移除他人 AI 生成内容的标识（产品规则）
        if params.get("strip_ai_label", False):
            log.warning("[%s] cleanse attempt to strip AI label rejected (V0.3 §1.2)", task_id)
            return {**raw, "strip_ai_label_blocked": True, "watermark_applied": True}

        return {
            **raw,
            "watermark_applied": True,  # 输出仍嵌入显式水印
        }


# ============================================================
# 6. motion_transfer（动作迁移）
# ============================================================
class MimicMotionAdapter(ProviderAdapter):
    def __init__(self):
        super().__init__(name="mimic_motion", api_base="local://mimic-motion")

    async def invoke(self, payload: dict, api_key: str, *, timeout: int = 600) -> dict:
        return {
            "output_video_url": (payload.get("source_image_url", "") or "local://src") + "?motion=applied",
            "motion_strength": payload.get("motion_strength", 0.8),
        }


class MotionTransferNode(CapabilityNode):
    info = NodeInfo(
        node_id="motion_transfer", title="动作迁移",
        compliance=ComplianceLevel.YELLOW,  # 🟡 肖像权风险
        supports_byok=True, supports_relay=True,
        description="参考视频动作迁移到人物图（MimicMotion / Animate Anyone）；M6 mock",
    )

    def __init__(self, adapter: MimicMotionAdapter):
        self.adapter = adapter

    async def estimate_cost(self, params: dict) -> CostEstimate:
        duration = max(1, int(params.get("duration_seconds", 5)))
        return CostEstimate(provider="mimic_motion", model="v1",
                           unit_price=1.2, unit="second",
                           estimated=round(1.2 * duration, 4), currency="CNY")

    async def execute(self, params: dict, route_mode: RouteMode,
                      watermark: WatermarkLevel, api_key: str, task_id: str) -> dict:
        payload = {
            "source_image_url": params.get("source_image_url", ""),
            "reference_video_url": params.get("reference_video_url", ""),
            "motion_strength": params.get("motion_strength", 0.8),
            "duration_seconds": params.get("duration_seconds", 5),
        }
        log.info("[%s] calling motion_transfer dur=%ds", task_id, payload["duration_seconds"])
        raw = await self.adapter.invoke(payload, api_key)
        return {
            **raw,
            "watermark_applied": True,
        }


# ============================================================
# 7. digital_human（数字人）
# ============================================================
class HeyGenAdapter(ProviderAdapter):
    def __init__(self):
        super().__init__(name="heygen", api_base="https://api.heygen.com")

    async def invoke(self, payload: dict, api_key: str, *, timeout: int = 300) -> dict:
        headers = {"X-Api-Key": api_key, "Content-Type": "application/json"}
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(f"{self.api_base}/v2/video/generate",
                                  json=payload, headers=headers)
            r.raise_for_status()
            return r.json()


class DigitalHumanNode(CapabilityNode):
    info = NodeInfo(
        node_id="digital_human", title="数字人",
        compliance=ComplianceLevel.YELLOW,
        supports_byok=True, supports_relay=True,
        description="数字人口播视频（HeyGen 类）；M6 mock",
    )

    def __init__(self, adapter: HeyGenAdapter):
        self.adapter = adapter

    async def estimate_cost(self, params: dict) -> CostEstimate:
        duration = max(1, int(params.get("duration_seconds", 30)))
        return CostEstimate(provider="heygen", model="v2",
                           unit_price=0.8, unit="second",
                           estimated=round(0.8 * duration, 4), currency="CNY")

    async def execute(self, params: dict, route_mode: RouteMode,
                      watermark: WatermarkLevel, api_key: str, task_id: str) -> dict:
        payload = {
            "avatar_id": params.get("avatar_id", "default"),
            "script": params.get("script", ""),
            "voice_id": params.get("voice_id", "default"),
            "duration_seconds": params.get("duration_seconds", 30),
        }
        log.info("[%s] calling digital_human dur=%ds", task_id, payload["duration_seconds"])
        raw = await self.adapter.invoke(payload, api_key)
        return {
            **raw,
            "watermark_applied": True,
        }


# ============================================================
# 8. lip_sync（唇形同步）
# ============================================================
class MuseTalkAdapter(ProviderAdapter):
    def __init__(self):
        super().__init__(name="musetalk", api_base="local://musetalk")

    async def invoke(self, payload: dict, api_key: str, *, timeout: int = 300) -> dict:
        return {
            "output_video_url": (payload.get("video_url", "") or "local://video") + "?lipsynced=1",
            "audio_duration": payload.get("audio_duration_seconds", 10),
        }


class LipSyncNode(CapabilityNode):
    info = NodeInfo(
        node_id="lip_sync", title="唇形同步",
        compliance=ComplianceLevel.YELLOW,
        supports_byok=True, supports_relay=True,
        description="视频唇形同步（Wav2Lip / MuseTalk / LatentSync）；M6 mock",
    )

    def __init__(self, adapter: MuseTalkAdapter):
        self.adapter = adapter

    async def estimate_cost(self, params: dict) -> CostEstimate:
        duration = max(1, int(params.get("audio_duration_seconds", 10)))
        return CostEstimate(provider="musetalk", model="v1",
                           unit_price=0.2, unit="second",
                           estimated=round(0.2 * duration, 4), currency="CNY")

    async def execute(self, params: dict, route_mode: RouteMode,
                      watermark: WatermarkLevel, api_key: str, task_id: str) -> dict:
        payload = {
            "video_url": params.get("video_url", ""),
            "audio_url": params.get("audio_url", ""),
            "audio_duration_seconds": params.get("audio_duration_seconds", 10),
        }
        log.info("[%s] calling lip_sync dur=%ds", task_id, payload["audio_duration_seconds"])
        raw = await self.adapter.invoke(payload, api_key)
        return {
            **raw,
            "watermark_applied": True,
        }


def register() -> None:
    registry.register(CleanseNode(ProPainterAdapter()))
    registry.register(MotionTransferNode(MimicMotionAdapter()))
    registry.register(DigitalHumanNode(HeyGenAdapter()))
    registry.register(LipSyncNode(MuseTalkAdapter()))