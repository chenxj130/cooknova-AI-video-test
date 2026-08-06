"""
TryOn 节点（M4 · 🔴 能力）：虚拟换装。
与 FaceSwap 共用合规骨架（拒绝 CLEAN 档、强制显式水印、必须令牌）。
Mock 实现：M4 演示用；M5 接 IDM-VTON/OOTDiffusion 本地引擎。
"""
from __future__ import annotations

import logging

from ai_platform_protocol import (
    ComplianceLevel, NodeInfo, RouteMode, WatermarkLevel,
)
from ..core.capability import CapabilityNode, CostEstimate, ProviderAdapter, registry

log = logging.getLogger("node.try_on")


class IDMVTONAdapter(ProviderAdapter):
    def __init__(self):
        super().__init__(name="idm_vton", api_base="local://idm-vton")

    async def invoke(self, payload: dict, api_key: str, *, timeout: int = 300) -> dict:
        return {
            "output_url": (payload.get("person_url", "") or "local://person") + "?tryon=1",
            "garments_applied": len(payload.get("garment_ids", [])),
            "provider": "idm_vton_mock",
            "note": "M4 mock — M5 接 IDM-VTON 真实引擎",
        }


class TryOnNode(CapabilityNode):
    info = NodeInfo(
        node_id="try_on", title="🔴 虚拟换装",
        compliance=ComplianceLevel.RED,
        supports_byok=False,
        supports_relay=True,
        requires_token=True,
        description="虚拟试穿/换装 — 必须合规令牌 + 永久显式水印（🔴）",
    )

    def __init__(self, adapter: IDMVTONAdapter):
        self.adapter = adapter

    async def estimate_cost(self, params: dict) -> CostEstimate:
        n = max(1, int(params.get("n", 1)))
        return CostEstimate(provider="idm_vton", model="mock",
                           unit_price=0.45, unit="image",
                           estimated=round(0.45 * n, 4), currency="CNY")

    async def execute(self, params: dict, route_mode: RouteMode,
                      watermark: WatermarkLevel, api_key: str, task_id: str) -> dict:
        payload = {
            "person_url": params.get("person_url"),
            "garment_ids": params.get("garment_ids", []),
            "auth_record_id": params.get("compliance_token", "")[-32:],
        }
        raw = await self.adapter.invoke(payload, api_key)
        return {
            **raw,
            "watermark_applied": True,
            "watermark_level_effective": WatermarkLevel.STANDARD.value,
            "watermark_policy": "RED-LEVEL: 任何档位永久显式标识（GB 45438-2025）",
            "compliance": {
                "level": "red",
                "auth_record_id": payload["auth_record_id"],
                "rule_applied": "V0.3 §1.2",
            },
        }


def register() -> None:
    registry.register(TryOnNode(IDMVTONAdapter()))