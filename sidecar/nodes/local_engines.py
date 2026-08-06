"""
真实本地引擎适配器接口（M5）。
M5 提供三个生产级 Adapter 骨架（生产部署需本地有对应服务）：
  - ComfyUIAdapter：通过 HTTP 调用本地 ComfyUI server（端口 8188）
  - FaceFusionAdapter：调用 FaceFusion 进程或 HTTP API
  - IDMVTONAdapter：调用 IDM-VTON 服务
M4 的 FaceSwapNode/TryOnNode 已用 mock adapter；M5 替换为真实 adapter 时
只需在 register() 中选择 provider。
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from ..core.capability import ProviderAdapter

log = logging.getLogger("local_engines")


class ComfyUIAdapter(ProviderAdapter):
    """
    ComfyUI HTTP API 适配器（端口 8188 默认）。
    提交 prompt + 工作流 JSON → 轮询历史获取产物 URL。
    """
    def __init__(self, base_url: str = "http://127.0.0.1:8188"):
        super().__init__(name="comfyui", api_base=base_url)

    async def invoke(self, payload: dict, api_key: str = "", *, timeout: int = 600) -> dict:
        workflow = payload.get("workflow", {})
        if not workflow:
            raise ValueError("ComfyUIAdapter.invoke requires 'workflow' in payload")
        headers = {}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        async with httpx.AsyncClient(timeout=30) as client:
            # 1) 提交 prompt
            r = await client.post(f"{self.api_base}/prompt",
                                  json={"prompt": workflow}, headers=headers)
            r.raise_for_status()
            prompt_id = r.json().get("prompt_id")

            # 2) 轮询历史
            deadline = asyncio.get_event_loop().time() + timeout
            while asyncio.get_event_loop().time() < deadline:
                h = await client.get(f"{self.api_base}/history/{prompt_id}", headers=headers)
                if h.status_code == 200 and h.json():
                    history = h.json()
                    outputs = history.get(prompt_id, {}).get("outputs", {})
                    images = []
                    for node_out in outputs.values():
                        images.extend(node_out.get("images", []))
                    return {"prompt_id": prompt_id, "images": images, "status": "success"}
                await asyncio.sleep(2)
            raise TimeoutError(f"ComfyUI task {prompt_id} timeout")


class FaceFusionAdapter(ProviderAdapter):
    """FaceFusion 本地 HTTP API 适配器（默认端口 7860）。"""
    def __init__(self, base_url: str = "http://127.0.0.1:7860"):
        super().__init__(name="face_fusion", api_base=base_url)

    async def invoke(self, payload: dict, api_key: str = "", *, timeout: int = 600) -> dict:
        # FaceFusion 通常提供 face-swap / face-restore 等端点
        endpoint = payload.get("endpoint", "/face-swap")
        headers = {}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(f"{self.api_base}{endpoint}",
                                  json=payload.get("params", {}), headers=headers)
            r.raise_for_status()
            data = r.json()
            return {
                "output_url": data.get("output_url", ""),
                "provider": "face_fusion",
                "faces_swapped": len(payload.get("face_ids", [])),
            }


class IDMVTONAdapter(ProviderAdapter):
    """IDM-VTON 本地服务适配器（默认端口 7861）。"""
    def __init__(self, base_url: str = "http://127.0.0.1:7861"):
        super().__init__(name="idm_vton", api_base=base_url)

    async def invoke(self, payload: dict, api_key: str = "", *, timeout: int = 300) -> dict:
        endpoint = "/try-on"
        headers = {}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(f"{self.api_base}{endpoint}",
                                  json=payload, headers=headers)
            r.raise_for_status()
            data = r.json()
            return {
                "output_url": data.get("output_url", ""),
                "garments_applied": len(payload.get("garment_ids", [])),
                "provider": "idm_vton",
            }