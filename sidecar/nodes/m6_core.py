"""
M6 4 核心节点：music_gen / tts / vision2text / enhance。
全部走统一 Provider Adapter 模式；水印/审计/路由复用合规骨架。
"""
from __future__ import annotations

import logging
from typing import Any

import httpx

from ai_platform_protocol import (
    ComplianceLevel, NodeInfo, RouteMode, WatermarkLevel,
)
from ..core.capability import CapabilityNode, CostEstimate, ProviderAdapter, registry

log = logging.getLogger("m6.nodes")


# ============================================================
# 1. music_gen（Suno 类）
# ============================================================
class SunoAdapter(ProviderAdapter):
    """Suno / Udio 类 API Adapter（M6 mock）。"""
    def __init__(self, api_base: str):
        super().__init__(name="suno", api_base=api_base)

    async def invoke(self, payload: dict, api_key: str, *, timeout: int = 180) -> dict:
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(f"{self.api_base}/generate", json=payload, headers=headers)
            r.raise_for_status()
            return r.json()


class MusicGenNode(CapabilityNode):
    info = NodeInfo(
        node_id="music_gen", title="音乐生成",
        compliance=ComplianceLevel.GREEN,
        supports_byok=True, supports_relay=True,
        description="AI 作曲配乐（Suno/Udio 类）；M6 mock，生产对接用户 Key",
    )

    def __init__(self, adapter: SunoAdapter):
        self.adapter = adapter

    async def estimate_cost(self, params: dict) -> CostEstimate:
        duration = max(10, int(params.get("duration_seconds", 60)))
        return CostEstimate(provider="suno", model=params.get("model", "suno-v3"),
                           unit_price=0.05, unit="second",
                           estimated=round(0.05 * duration, 4), currency="CNY")

    async def execute(self, params: dict, route_mode: RouteMode,
                      watermark: WatermarkLevel, api_key: str, task_id: str) -> dict:
        payload = {
            "prompt": params.get("prompt", ""),
            "duration_seconds": params.get("duration_seconds", 60),
            "instrumental": params.get("instrumental", False),
        }
        log.info("[%s] calling music_gen prompt=%r dur=%ds",
                 task_id, payload["prompt"][:30], payload["duration_seconds"])
        raw = await self.adapter.invoke(payload, api_key)
        return {
            "audio_url": raw.get("audio_url", ""),
            "duration_seconds": payload["duration_seconds"],
            "watermark_applied": True,
        }


# ============================================================
# 2. tts（GPT-SoVITS / edge-tts）
# ============================================================
class EdgeTTSAdapter(ProviderAdapter):
    """edge-tts 走 Microsoft Edge 公开接口（BYOK 不需要 Key）。"""
    def __init__(self):
        super().__init__(name="edge_tts", api_base="https://speech.platform.bing.com")

    async def invoke(self, payload: dict, api_key: str, *, timeout: int = 60) -> dict:
        # 实际 edge-tts 调用通过 websockets；M6 mock 返回 SSML 路径
        return {
            "audio_url": f"local://tts/{payload.get('text', '')[:20]}.mp3",
            "voice": payload.get("voice", "zh-CN-XiaoxiaoNeural"),
        }


class TTSNode(CapabilityNode):
    info = NodeInfo(
        node_id="tts", title="语音合成 TTS",
        compliance=ComplianceLevel.GREEN,
        supports_byok=True, supports_relay=True,
        description="TTS（Microsoft edge-tts / GPT-SoVITS）；M6 mock",
    )

    def __init__(self, adapter: EdgeTTSAdapter):
        self.adapter = adapter

    async def estimate_cost(self, params: dict) -> CostEstimate:
        chars = len(params.get("text", ""))
        return CostEstimate(provider="edge_tts", model="edge-v1",
                           unit_price=0.0002, unit="char",
                           estimated=round(0.0002 * chars, 4), currency="CNY")

    async def execute(self, params: dict, route_mode: RouteMode,
                      watermark: WatermarkLevel, api_key: str, task_id: str) -> dict:
        payload = {
            "text": params.get("text", ""),
            "voice": params.get("voice", "zh-CN-XiaoxiaoNeural"),
            "rate": params.get("rate", "+0%"),
        }
        log.info("[%s] calling tts voice=%s chars=%d", task_id, payload["voice"], len(payload["text"]))
        raw = await self.adapter.invoke(payload, api_key)
        return {
            "audio_url": raw.get("audio_url", ""),
            "voice": raw.get("voice"),
            "watermark_applied": False,  # 音频水印由 MediaKit/AutoCut 阶段做
        }


# ============================================================
# 3. vision2text（图片描述 / 反推 prompt）
# ============================================================
class JoyCaptionAdapter(ProviderAdapter):
    """JoyCaption / WD14 类 Adapter（生产对接云 API 或本地 HTTP 服务）。"""
    def __init__(self, api_base: str = "https://api.joycaption.com/v1"):
        super().__init__(name="joy_caption", api_base=api_base)

    async def invoke(self, payload: dict, api_key: str, *, timeout: int = 60) -> dict:
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(f"{self.api_base}/caption", json=payload, headers=headers)
            r.raise_for_status()
            return r.json()


class Vision2TextNode(CapabilityNode):
    info = NodeInfo(
        node_id="vision2text", title="视觉理解（反推 prompt）",
        compliance=ComplianceLevel.GREEN,
        supports_byok=True, supports_relay=True,
        description="图片→文本/标签（JoyCaption / WD14）；用于 prompt 反推",
    )

    def __init__(self, adapter: JoyCaptionAdapter):
        self.adapter = adapter

    async def estimate_cost(self, params: dict) -> CostEstimate:
        n = max(1, len(params.get("image_urls", [])))
        return CostEstimate(provider="joy_caption", model="v1",
                           unit_price=0.005, unit="image",
                           estimated=round(0.005 * n, 4), currency="CNY")

    async def execute(self, params: dict, route_mode: RouteMode,
                      watermark: WatermarkLevel, api_key: str, task_id: str) -> dict:
        payload = {"image_urls": params.get("image_urls", [])}
        log.info("[%s] calling vision2text images=%d", task_id, len(payload["image_urls"]))
        raw = await self.adapter.invoke(payload, api_key)
        return {
            "caption": raw.get("caption", ""),
            "tags": raw.get("tags", []),
            "image_count": len(payload["image_urls"]),
        }


# ============================================================
# 4. enhance（图像超分）
# ============================================================
class RealESRGANAdapter(ProviderAdapter):
    def __init__(self):
        super().__init__(name="realesrgan", api_base="local://realesrgan")

    async def invoke(self, payload: dict, api_key: str, *, timeout: int = 120) -> dict:
        return {
            "output_url": (payload.get("image_url", "") or "local://input") + "?upscaled=4x",
            "scale": payload.get("scale", 4),
        }


class EnhanceNode(CapabilityNode):
    info = NodeInfo(
        node_id="enhance", title="图像增强（超分）",
        compliance=ComplianceLevel.GREEN,
        supports_byok=True, supports_relay=True,
        description="图像超分辨率（Real-ESRGAN / SUPIR）；M6 mock",
    )

    def __init__(self, adapter: RealESRGANAdapter):
        self.adapter = adapter

    async def estimate_cost(self, params: dict) -> CostEstimate:
        scale = max(2, int(params.get("scale", 4)))
        return CostEstimate(provider="realesrgan", model=f"x{scale}",
                           unit_price=0.08, unit="image",
                           estimated=0.08, currency="CNY")

    async def execute(self, params: dict, route_mode: RouteMode,
                      watermark: WatermarkLevel, api_key: str, task_id: str) -> dict:
        payload = {
            "image_url": params.get("image_url", ""),
            "scale": params.get("scale", 4),
        }
        log.info("[%s] calling enhance scale=x%d", task_id, payload["scale"])
        raw = await self.adapter.invoke(payload, api_key)
        return {
            "output_url": raw.get("output_url", ""),
            "scale": payload["scale"],
            "watermark_applied": True,
        }


def register() -> None:
    registry.register(MusicGenNode(SunoAdapter("https://api.suno.ai/v1")))
    registry.register(TTSNode(EdgeTTSAdapter()))
    registry.register(Vision2TextNode(JoyCaptionAdapter()))
    registry.register(EnhanceNode(RealESRGANAdapter()))
    log.info("m6_core.register() registered %d nodes", 4)