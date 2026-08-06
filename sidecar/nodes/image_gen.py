"""
ImageGen 节点扩展（M2）：
  - 接受 reference_images / consistency_strategy / lora_path 字段（M1.5 §6）
  - 透传到 Provider Adapter（云端按 Provider 能力降级；本地 ComfyUI 走 IP-Adapter/LoRA/Reference-only）
  - 关键帧产物写入 consistency_proof 元数据
M0 现状：调用 Seedream 5，本步骤加入参考图与一致性策略参数。
"""
from __future__ import annotations

import logging
from typing import Any

from ai_platform_protocol import (
    ComplianceLevel, NodeInfo, RouteMode, WatermarkLevel,
)
from ..core.capability import CapabilityNode, CostEstimate, ProviderAdapter, registry

log = logging.getLogger("node.image_gen")


class JimengAdapter(ProviderAdapter):
    """Seedream 5（图像）走火山引擎 OpenAI 兼容接口（示意）。"""
    def __init__(self, api_base: str):
        super().__init__(name="jimeng", api_base=api_base)

    async def invoke(self, payload: dict, api_key: str, *, timeout: int = 120) -> dict:
        import httpx
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(f"{self.api_base}/images/generations", headers=headers, json=payload)
            r.raise_for_status()
            return r.json()


# M2：Provider 能力描述，用于按能力降级
PROVIDER_CAPABILITIES = {
    "jimeng": {"reference_images": "soft", "consistency_strategy": ["prompt_only"]},
    "kling":   {"reference_images": "video_role_ref", "consistency_strategy": ["role_video_ref"]},
    "comfyui": {"reference_images": "full", "consistency_strategy": ["ip_adapter_plus", "lora_mix", "reference_only"]},
}


class ImageGenNode(CapabilityNode):
    info = NodeInfo(
        node_id="image_gen", title="图片生成",
        compliance=ComplianceLevel.GREEN,
        supports_byok=True, supports_relay=True,
        requires_token=False,
        description="文生图（含 M1.5 角色一致性扩展：reference_images / consistency_strategy）",
    )

    def __init__(self, adapter: ProviderAdapter, provider_name: str = "jimeng"):
        self.adapter = adapter
        self.provider_name = provider_name

    async def estimate_cost(self, params: dict) -> CostEstimate:
        n = max(1, int(params.get("n", 1)))
        per_image = 0.12
        ref_count = len(params.get("reference_images") or [])
        # 参考图越多成本上升（IP-Adapter 计算量）
        per_image *= (1.0 + 0.05 * ref_count)
        return CostEstimate(
            provider=self.provider_name, model=params.get("model", "seedream-5-pro"),
            unit_price=per_image, unit="image",
            estimated=round(per_image * n, 4), currency="CNY",
        )

    @staticmethod
    def _adapt_payload(params: dict, provider: str) -> dict:
        """按 Provider 能力降级：参考图字段映射到该 Provider 支持的入参。"""
        cap = PROVIDER_CAPABILITIES.get(provider, PROVIDER_CAPABILITIES["jimeng"])
        ref_level = cap["reference_images"]
        strategy = params.get("consistency_strategy", "ip_adapter_plus")

        # 基础 payload（M0）
        payload = {
            "model": params.get("model", "seedream-5-pro"),
            "prompt": params.get("prompt", ""),
            "negative_prompt": params.get("negative_prompt", ""),
            "n": params.get("n", 1),
            "size": params.get("size", "1024x1024"),
        }
        # 参考图降级映射
        refs = params.get("reference_images") or []
        if refs and ref_level == "soft":
            # Seedream 等：把参考图描述注入 prompt
            descs = []
            for r in refs:
                cid = r.get("character_id", "?")
                weight = r.get("weight", 0.85)
                descs.append(f"参考角色 {cid}（强度 {weight}）")
            payload["prompt"] += "\n\n" + "; ".join(descs)
        elif refs and ref_level == "video_role_ref":
            # Kling：作为角色参考视频/图上传（M2 留接口，实际 POST 文件另行）
            payload["role_reference_images"] = [r.get("url") for r in refs if r.get("url")]
        elif refs and ref_level == "full":
            # ComfyUI：完整 IP-Adapter 协议
            payload["ip_adapter_images"] = refs
            payload["consistency_strategy"] = strategy
            if strategy == "lora_mix" and params.get("lora_path"):
                payload["lora_path"] = params["lora_path"]
        return payload

    async def execute(self, params: dict, route_mode: RouteMode,
                      watermark: WatermarkLevel, api_key: str, task_id: str) -> dict:
        prompt = params.get("prompt")
        if not prompt:
            raise ValueError("prompt 不能为空")
        payload = self._adapt_payload(params, self.provider_name)
        log.info("[%s] calling image_gen model=%s refs=%d strategy=%s",
                 task_id, payload["model"],
                 len(params.get("reference_images") or []),
                 params.get("consistency_strategy", "ip_adapter_plus"))
        resp = await self.adapter.invoke(payload, api_key)
        urls = [d.get("url") for d in resp.get("data", []) if d.get("url")]

        # 一致性证明（M1.5 §6）：每个产物附带 consistency_proof
        result = {
            "images": [
                {"url": u, "watermark_applied": True,
                 "consistency_proof": {
                     "strategy": params.get("consistency_strategy", "ip_adapter_plus"),
                     "ref_count": len(params.get("reference_images") or []),
                     "model_id": payload["model"],
                     "computed_at": params.get("computed_at"),
                 }} for u in urls
            ],
            "model": payload["model"],
            "provider_capabilities": PROVIDER_CAPABILITIES.get(self.provider_name),
        }
        return result


def register() -> None:
    from ..core.config import settings
    registry.register(ImageGenNode(JimengAdapter(settings.jimeng_api_base), provider_name="jimeng"))