"""DeepSeek Provider Adapter（BYOK + RELAY 模式同走 HTTP chat completions）。"""
from __future__ import annotations

import httpx

from ..core.capability import ProviderAdapter


class DeepSeekAdapter(ProviderAdapter):
    def __init__(self, api_base: str):
        super().__init__(name="deepseek", api_base=api_base)

    async def invoke(self, payload: dict, api_key: str, *, timeout: int = 60) -> dict:
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(
                f"{self.api_base}/chat/completions",
                headers=headers, json=payload,
            )
            r.raise_for_status()
            return r.json()