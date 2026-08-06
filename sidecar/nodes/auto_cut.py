"""
AutoCut 节点（M4）：智能混剪。
策略（M4 简化版）：
  1. 输入：若干片段路径 + 每段的时长分配
  2. 用 FFmpeg concat demuxer 拼接
  3. 输出最终成片
生产可扩展：场景检测（PySceneDetect）+ 镜头评分 + 自动选段。
"""
from __future__ import annotations

import asyncio
import logging
import tempfile
from pathlib import Path
from typing import Any

from ai_platform_protocol import (
    ComplianceLevel, NodeInfo, RouteMode, WatermarkLevel,
)
from ..core.capability import CapabilityNode, CostEstimate, registry
from .media_kit import _run_ffmpeg

log = logging.getLogger("node.auto_cut")


class AutoCutNode(CapabilityNode):
    info = NodeInfo(
        node_id="auto_cut", title="智能混剪",
        compliance=ComplianceLevel.GREEN,
        supports_byok=False, supports_relay=False,
        requires_token=False,
        description="FFmpeg concat demuxer 拼接多片段；M4 简化版（生产可接 PySceneDetect）",
    )

    async def estimate_cost(self, params: dict) -> CostEstimate:
        n = len(params.get("clips", []))
        return CostEstimate(provider="local", model="ffmpeg-concat",
                           unit_price=0.0, unit="clip",
                           estimated=0.0, currency="CNY")

    async def execute(self, params: dict, route_mode: RouteMode,
                      watermark: WatermarkLevel, api_key: str, task_id: str) -> dict:
        clips = params.get("clips", [])
        if not clips:
            raise ValueError("clips 不能为空")

        out_dir = Path(tempfile.mkdtemp(prefix="ai_autocut_"))
        list_file = out_dir / "concat.txt"
        # FFmpeg concat demuxer 格式
        list_file.write_text("\n".join(f"file '{c}'" for c in clips), encoding="utf-8")
        output = out_dir / "final.mp4"

        rc, _, err = await _run_ffmpeg([
            "-y", "-f", "concat", "-safe", "0", "-i", str(list_file),
            "-c", "copy", str(output),
        ])
        if rc != 0:
            # -c copy 失败时尝试转码
            rc, _, err = await _run_ffmpeg([
                "-y", "-f", "concat", "-safe", "0", "-i", str(list_file),
                "-c:v", "libx264", "-c:a", "aac", str(output),
            ])
            if rc != 0:
                raise RuntimeError(f"autocut failed: {err[-300:]}")

        return {
            "op": "auto_cut",
            "output_path": str(output),
            "clip_count": len(clips),
            "size_bytes": output.stat().st_size,
        }


def register() -> None:
    registry.register(AutoCutNode())