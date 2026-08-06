"""
本地运行时（M4）：硬件探测 + 模型管理骨架。
策略：
  - 探测：OS / GPU / 显存 / ffmpeg 可用性
  - 缓存探测结果（避免重复探测）
  - 据此构建"能力探测矩阵"，供 UI 动态启停（V0.3 §4.2）
M4 仅实现骨架；M5 接入实际模型下载与推理。
"""
from __future__ import annotations

import logging
import platform
import shutil
import subprocess
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional

log = logging.getLogger("local_runtime")


@dataclass
class HardwareProbe:
    os: str = ""                     # "windows" / "darwin" / "linux"
    cpu_arch: str = ""               # "x86_64" / "arm64"
    gpu_vendor: str = ""             # "nvidia" / "apple" / "amd" / ""
    gpu_name: str = ""
    vram_gb: float = 0.0
    has_ffmpeg: bool = False
    has_cuda: bool = False
    has_mps: bool = False            # macOS Apple Silicon
    python_version: str = ""
    available_skills: list[str] = field(default_factory=list)


def _detect_os() -> str:
    s = platform.system().lower()
    return {"darwin": "darwin", "windows": "windows", "linux": "linux"}.get(s, s)


def _detect_gpu_linux() -> tuple[str, str, float, bool]:
    """探测 NVIDIA GPU（Linux/Windows）。"""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=5)
        if out.returncode == 0 and out.stdout.strip():
            line = out.stdout.strip().split("\n")[0]
            name, mem = line.split(",")
            return ("nvidia", name.strip(), float(mem.strip()) / 1024.0, True)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    return ("", "", 0.0, False)


def _detect_gpu_macos() -> tuple[str, str, float, bool]:
    """macOS：识别 Apple Silicon / Intel。"""
    arch = platform.machine().lower()
    if arch == "arm64":
        return ("apple", "Apple Silicon (MPS)", 0.0, True)  # 统一内存，VRAM 不可精确读取
    return ("", "Intel", 0.0, False)


@dataclass
class LocalEngineProbe:
    """K06（M6）：真实本地引擎进程探测。"""
    comfyui_running: bool = False       # 端口 8188
    comfyui_url: str = ""
    facefusion_running: bool = False     # 端口 7860
    facefusion_url: str = ""
    idm_vton_running: bool = False       # 端口 7861
    idm_vton_url: str = ""


async def _probe_local_engine(host: str, port: int, timeout: float = 2.0) -> Optional[str]:
    """异步探测本地端口（K06）。返回 URL 或 None。"""
    import asyncio as _asyncio
    try:
        reader, writer = await _asyncio.wait_for(
            _asyncio.open_connection(host, port), timeout=timeout,
        )
        writer.close()
        await writer.wait_closed()
        return f"http://{host}:{port}"
    except Exception:
        return None


async def probe_local_engines_async() -> LocalEngineProbe:
    """K06：异步探测三个本地引擎端口。"""
    import asyncio as _asyncio
    comfy, ff, idm = await _asyncio.gather(
        _probe_local_engine("127.0.0.1", 8188),
        _probe_local_engine("127.0.0.1", 7860),
        _probe_local_engine("127.0.0.1", 7861),
    )
    return LocalEngineProbe(
        comfyui_running=comfy is not None, comfyui_url=comfy or "",
        facefusion_running=ff is not None, facefusion_url=ff or "",
        idm_vton_running=idm is not None, idm_vton_url=idm or "",
    )


@dataclass
class SkillAvailability:
    text_gen_local: bool = False
    image_gen_local: bool = False
    video_gen_local: bool = False
    audio_gen_local: bool = False
    tts_local: bool = False
    face_swap_local: bool = False
    try_on_local: bool = False
    lipsync_local: bool = False
    motion_transfer_local: bool = False


def _build_skill_matrix(probe: HardwareProbe) -> SkillAvailability:
    """
    基于探测结果推导哪些本地能力可用。
    V0.3 §4.2 双端适配矩阵：macOS 无 CUDA 时 AI 能力自动路由云端。
    """
    has_nvidia = probe.has_cuda and probe.vram_gb >= 8
    has_apple = probe.has_mps
    if not (has_nvidia or has_apple):
        return SkillAvailability()  # 全部 False（仅基础 CPU 能力）
    return SkillAvailability(
        text_gen_local=has_nvidia or has_apple,
        image_gen_local=has_nvidia or has_apple,
        video_gen_local=has_nvidia,
        audio_gen_local=True,
        tts_local=True,
        face_swap_local=has_nvidia,       # FaceFusion 主要跑 NVIDIA
        try_on_local=has_nvidia or has_apple,
        lipsync_local=has_nvidia,
        motion_transfer_local=has_nvidia,
    )


class LocalRuntime:
    """单例本地运行时（M4 骨架）。"""

    _instance: Optional["LocalRuntime"] = None

    def __init__(self):
        self._probe: Optional[HardwareProbe] = None
        self._skills: Optional[SkillAvailability] = None

    @classmethod
    def instance(cls) -> "LocalRuntime":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def probe(self, force: bool = False) -> HardwareProbe:
        if self._probe is not None and not force:
            return self._probe
        p = HardwareProbe()
        p.os = _detect_os()
        p.cpu_arch = platform.machine().lower()
        p.python_version = platform.python_version()
        p.has_ffmpeg = shutil.which("ffmpeg") is not None

        if p.os in ("linux", "windows"):
            vendor, name, vram, cuda = _detect_gpu_linux()
            p.gpu_vendor = vendor; p.gpu_name = name; p.vram_gb = vram; p.has_cuda = cuda
        elif p.os == "darwin":
            vendor, name, vram, mps = _detect_gpu_macos()
            p.gpu_vendor = vendor; p.gpu_name = name; p.vram_gb = vram; p.has_mps = mps

        self._probe = p
        log.info("hardware probe: %s", asdict(p))
        return p

    def skills(self) -> SkillAvailability:
        if self._skills is None:
            self._skills = _build_skill_matrix(self.probe())
        return self._skills

    def snapshot(self) -> dict:
        """供 UI / API 一次性获取探测 + 能力矩阵。"""
        p = self.probe()
        s = self.skills()
        return {"probe": asdict(p), "skills": asdict(s)}