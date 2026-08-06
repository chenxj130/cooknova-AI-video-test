"""
MediaKit 节点（M4）：FFmpeg 封装（音频提取/切片/转码）。
纯本地节点，不涉及云端 API。走 subprocess 调用 ffmpeg（系统需安装）。
"""
from __future__ import annotations

import asyncio
import logging
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from ai_platform_protocol import (
    ComplianceLevel, NodeInfo, RouteMode, WatermarkLevel,
)
from ..core.capability import CapabilityNode, CostEstimate, registry

log = logging.getLogger("node.media_kit")


def _ffmpeg_path() -> str | None:
    return shutil.which("ffmpeg")


async def _run_ffmpeg(args: list[str]) -> tuple[int, str, str]:
    """异步执行 ffmpeg 命令。"""
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg", *args,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    return proc.returncode or 0, stdout.decode(errors="replace"), stderr.decode(errors="replace")


class MediaKitNode(CapabilityNode):
    info = NodeInfo(
        node_id="media_kit", title="媒体工具（FFmpeg 封装）",
        compliance=ComplianceLevel.GREEN,
        supports_byok=False,  # 纯本地
        supports_relay=False,
        requires_token=False,
        description="本地 FFmpeg 封装：音频提取 / 切片 / 转码（M4）",
    )

    @staticmethod
    async def _ffmpeg_or_403():
        if not _ffmpeg_path():
            raise RuntimeError("ffmpeg 未安装或不在 PATH；本地工具节点不可用")

    async def estimate_cost(self, params: dict) -> CostEstimate:
        return CostEstimate(provider="local", model="ffmpeg",
                           unit_price=0.0, unit="op",
                           estimated=0.0, currency="CNY")

    async def execute(self, params: dict, route_mode: RouteMode,
                      watermark: WatermarkLevel, api_key: str, task_id: str) -> dict:
        await self._ffmpeg_or_403()
        op = params.get("op", "extract_audio")
        input_path = params.get("input")
        if not input_path:
            raise ValueError("input 必填")

        out_dir = Path(tempfile.mkdtemp(prefix="ai_media_"))
        if op == "extract_audio":
            output = out_dir / "audio.wav"
            rc, _, err = await _run_ffmpeg(["-y", "-i", input_path, "-vn", "-acodec", "pcm_s16le", str(output)])
            if rc != 0:
                raise RuntimeError(f"ffmpeg failed: {err[-300:]}")
            return {"op": op, "output_path": str(output), "size_bytes": output.stat().st_size}

        elif op == "slice":
            start = params.get("start_seconds", 0)
            duration = params.get("duration_seconds", 5)
            output = out_dir / "slice.mp4"
            rc, _, err = await _run_ffmpeg([
                "-y", "-ss", str(start), "-i", input_path,
                "-t", str(duration), "-c", "copy", str(output),
            ])
            if rc != 0:
                raise RuntimeError(f"ffmpeg failed: {err[-300:]}")
            return {"op": op, "output_path": str(output), "size_bytes": output.stat().st_size}

        elif op == "transcode":
            target = params.get("target_format", "mp4")
            output = out_dir / f"output.{target}"
            vcodec = params.get("vcodec", "libx264")
            acodec = params.get("acodec", "aac")
            rc, _, err = await _run_ffmpeg([
                "-y", "-i", input_path, "-c:v", vcodec, "-c:a", acodec, str(output),
            ])
            if rc != 0:
                raise RuntimeError(f"ffmpeg failed: {err[-300:]}")
            return {"op": op, "output_path": str(output), "size_bytes": output.stat().st_size}

        else:
            raise ValueError(f"unsupported op: {op}")


def register() -> None:
    registry.register(MediaKitNode())