"""
FaceSwap 节点（M4 · 🔴 能力）：视频换人 / 换脸。
合规链路（V0.3 §1.2）：
  - 🔴 节点：requires_token=True
  - 执行前：ComplianceTokenGuard.verify(token) 三段 JWT 校验
  - 水印档位：拒绝 CLEAN（永远保留 STANDARD 显式）
  - 远程开关：可被云端禁用
  - 输出：永久显式水印 + 完整隐式标识（GB 45438-2025）
  - 审计：必写，含 auth_record_id

Mock 实现：M4 演示用，生产对接 FaceFusion/Roop。
"""
from __future__ import annotations

import logging
from typing import Any

from ai_platform_protocol import (
    ComplianceLevel, NodeInfo, RouteMode, WatermarkLevel,
)
from ..core.capability import CapabilityNode, CostEstimate, ProviderAdapter, registry

log = logging.getLogger("node.face_swap")


class FaceFusionAdapter(ProviderAdapter):
    """M4 mock：返回占位结果；M5 接 FaceFusion 本地引擎或云 API。"""
    def __init__(self):
        super().__init__(name="face_fusion", api_base="local://face-fusion")

    async def invoke(self, payload: dict, api_key: str, *, timeout: int = 600) -> dict:
        # Mock：返回源视频 URL + 人脸已被"换"的标记
        return {
            "output_url": payload.get("video_url", "") + "?swapped=1",
            "provider": "face_fusion_mock",
            "faces_swapped": len(payload.get("face_ids", [])),
            "note": "M4 mock — M5 接 FaceFusion 真实引擎",
        }


class FaceSwapNode(CapabilityNode):
    info = NodeInfo(
        node_id="face_swap", title="🔴 人物替换（视频换人）",
        compliance=ComplianceLevel.RED,
        supports_byok=False,        # 🔴 强制走代付通道（V0.3 R1）
        supports_relay=True,
        requires_token=True,         # 必须令牌
        description="视频换脸/换人 — 必须合规令牌 + 永久显式水印（🔴）",
    )

    def __init__(self, adapter: FaceFusionAdapter):
        self.adapter = adapter

    async def estimate_cost(self, params: dict) -> CostEstimate:
        duration = max(1, int(params.get("duration_seconds", 30)))
        # 🔴 能力按秒计费较高（合规审计 + 算力）
        per_sec = 0.85
        return CostEstimate(provider="face_fusion", model="mock",
                           unit_price=per_sec, unit="second",
                           estimated=round(per_sec * duration, 4), currency="CNY")

    async def execute(self, params: dict, route_mode: RouteMode,
                      watermark: WatermarkLevel, api_key: str, task_id: str) -> dict:
        # 调用 Mock Provider
        payload = {
            "video_url": params.get("video_url"),
            "face_ids": params.get("face_ids", []),
            "auth_record_id": params.get("compliance_token", "")[-32:],
        }
        raw = await self.adapter.invoke(payload, api_key)

        # 🔴 强制显式水印（V0.3 §1.2：所有档位保留）
        # 即使调用方传 clean，也强制改回 standard
        effective_watermark = WatermarkLevel.STANDARD

        return {
            **raw,
            "watermark_applied": True,
            "watermark_level_effective": effective_watermark.value,
            "watermark_policy": "RED-LEVEL: 任何档位永久显式标识（GB 45438-2025）",
            "compliance": {
                "level": "red",
                "auth_record_id": payload["auth_record_id"],
                "rule_applied": "V0.3 §1.2",
                "user_acknowledged": True,
            },
        }


def register() -> None:
    registry.register(FaceSwapNode(FaceFusionAdapter()))