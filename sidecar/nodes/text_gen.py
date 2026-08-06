"""
TextGen 节点：DeepSeek V4-Flash（与截图选型一致）。
M0 范围：聊天补全 + 系统提示词注入 + 成本预估。
"""
from __future__ import annotations

import logging
from typing import Any

from ai_platform_protocol import (
    ComplianceLevel, NodeInfo, RouteMode, WatermarkLevel,
)
from ..core.capability import CapabilityNode, CostEstimate, ProviderAdapter, registry
from .providers import DeepSeekAdapter

log = logging.getLogger("node.text_gen")

DEEPSEEK_FLASH_MODEL = "deepseek-v4-flash"
PRICE_INPUT_CNY_PER_1M = 1.0     # 约 $0.14/1M ≈ 1元/1M（汇率保守）
PRICE_OUTPUT_CNY_PER_1M = 3.0


class TextGenNode(CapabilityNode):
    info = NodeInfo(
        node_id="text_gen", title="AI 助手 / 文本生成",
        compliance=ComplianceLevel.GREEN,
        supports_byok=True, supports_relay=True,
        requires_token=False,
        description="基于 LLM 的对话与文案生成（覆盖原 AI 助手、话术生成）",
    )

    def __init__(self, adapter: ProviderAdapter):
        self.adapter = adapter

    async def estimate_cost(self, params: dict) -> CostEstimate:
        # 粗略估算：系统提示 + 消息总长
        msgs = params.get("messages", [])
        in_chars = sum(len(m.get("content", "")) for m in msgs)
        # 中文/英文混合按 1.5 字符 ≈ 1 token
        in_tokens = max(1, int(in_chars / 1.5))
        out_tokens = max(64, params.get("max_tokens", 512))
        cost = (in_tokens / 1_000_000) * PRICE_INPUT_CNY_PER_1M \
             + (out_tokens / 1_000_000) * PRICE_OUTPUT_CNY_PER_1M
        return CostEstimate(
            provider="deepseek", model=DEEPSEEK_FLASH_MODEL,
            unit_price=PRICE_INPUT_CNY_PER_1M, unit="1k_tokens",
            estimated=round(cost, 4), currency="CNY",
        )

    async def execute(self, params: dict, route_mode: RouteMode,
                      watermark: WatermarkLevel, api_key: str, task_id: str) -> dict:
        model = params.get("model", DEEPSEEK_FLASH_MODEL)
        messages = params.get("messages", [{"role": "user", "content": params.get("prompt", "")}])
        if not messages:
            raise ValueError("messages 不能为空")
        payload = {
            "model": model,
            "messages": messages,
            "temperature": params.get("temperature", 0.7),
            "max_tokens": params.get("max_tokens", 512),
            "stream": False,
        }
        log.info("[%s] calling deepseek model=%s route=%s", task_id, model, route_mode.value)
        resp = await self.adapter.invoke(payload, api_key)

        choice = (resp.get("choices") or [{}])[0]
        content = choice.get("message", {}).get("content", "")
        usage = resp.get("usage", {})
        return {
            "text": content,
            "model": model,
            "usage": {
                "prompt_tokens": usage.get("prompt_tokens", 0),
                "completion_tokens": usage.get("completion_tokens", 0),
                "total_tokens": usage.get("total_tokens", 0),
            },
            "raw_finish_reason": choice.get("finish_reason"),
        }


def register() -> None:
    from ..core.config import settings
    adapter = DeepSeekAdapter(settings.deepseek_api_base)
    registry.register(TextGenNode(adapter))