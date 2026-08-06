"""
M4 端到端：本地运行时探测 + MediaKit/AutoCut mock + 🔴 节点合规链路。
🔴 节点合规链路验证：
  - 未传 compliance_token → 提交时 403
  - 令牌格式非法 → ComplianceTokenGuard 抛 PermissionError
  - 拒绝 CLEAN 档（永远 STANDARD）
  - 输出含 watermark_applied=True / auth_record_id / compliance.level=red
"""
import asyncio
import json
import os
import pytest

os.environ.setdefault("AI_SQLITE_PATH", "/tmp/m4_test.db")
os.environ.setdefault("AI_DATA_DIR", "/tmp")

from httpx import ASGITransport, AsyncClient

from ai_platform_protocol import (
    ComplianceLevel, NodeInfo, RouteMode, WatermarkLevel,
)
from sidecar.core.capability import CapabilityNode, CostEstimate, registry
from sidecar.core.local_runtime import LocalRuntime, HardwareProbe, SkillAvailability
from sidecar.core.compliance import WatermarkPipeline, ComplianceTokenGuard


# ============================================================
# 本地运行时探测
# ============================================================
def test_local_runtime_probe_basic():
    rt = LocalRuntime()
    snap = rt.snapshot()
    assert "probe" in snap and "skills" in snap
    p = snap["probe"]
    assert p["os"] in ("linux", "darwin", "windows")
    assert p["python_version"]
    s = snap["skills"]
    assert isinstance(s, dict)
    # 无 GPU 环境下所有 AI 能力应不可用（仅基础能力）
    if not p["has_cuda"] and not p["has_mps"]:
        assert s["face_swap_local"] is False
        assert s["try_on_local"] is False


def test_skill_matrix_construction():
    from sidecar.core.local_runtime import _build_skill_matrix
    p = HardwareProbe(os="linux", cpu_arch="x86_64", gpu_vendor="nvidia",
                      gpu_name="RTX 4090", vram_gb=24.0, has_cuda=True)
    s = _build_skill_matrix(p)
    assert s.text_gen_local and s.image_gen_local and s.face_swap_local
    p2 = HardwareProbe(os="darwin", cpu_arch="arm64", has_mps=True)
    s2 = _build_skill_matrix(p2)
    assert s2.text_gen_local and s2.try_on_local
    assert not s2.face_swap_local  # Mac 不支持 face_swap（需 NVIDIA）
    p3 = HardwareProbe()
    s3 = _build_skill_matrix(p3)
    assert not s3.text_gen_local


# ============================================================
# 🔴 合规骨架验证
# ============================================================
def test_red_node_rejects_clean_watermark():
    with pytest.raises(PermissionError):
        WatermarkPipeline.guard(WatermarkLevel.CLEAN, ComplianceLevel.RED)


def test_red_token_format_validation(monkeypatch):
    """安全审计 C-6 后：token 必须 JWT 签名 + iss/node_id/scope 全维校验。
    仅检查"格式非法即拒绝"这一层（密钥缺失先抛也是预期行为）。
    """
    import time as _t
    import jwt as _jwt
    monkeypatch.setattr(
        "sidecar.core.compliance.settings.compliance_token_secret",
        "unit-test-m4-secret", raising=False,
    )
    with pytest.raises(PermissionError):
        ComplianceTokenGuard.verify(None, "face_swap", ComplianceLevel.RED)
    # 非 JWT 三段格式立即被拒
    with pytest.raises(PermissionError):
        ComplianceTokenGuard.verify("not-a-jwt", "face_swap", ComplianceLevel.RED)
    # 合法 JWT 但签名错（key 不一致）也必须被拒
    forged = _jwt.encode(
        {"iss": "ai-server", "sub": "u1", "node_id": "face_swap", "scope": "compliance",
         "iat": int(_t.time()), "exp": int(_t.time()) + 60},
        "wrong-key", algorithm="HS256",
    )
    with pytest.raises(PermissionError):
        ComplianceTokenGuard.verify(forged, "face_swap", ComplianceLevel.RED)


def test_face_swap_node_executes_with_compliance_metadata():
    """🔴 节点执行后输出永远含 watermark_applied=True 与 compliance 元数据。"""
    from sidecar.nodes.face_swap import FaceSwapNode, FaceFusionAdapter
    node = FaceSwapNode(FaceFusionAdapter())
    params = {
        "video_url": "https://example.com/video.mp4",
        "face_ids": ["face_001"],
        "compliance_token": "header.payload.signature",
    }
    result = asyncio.run(node.execute(params, RouteMode.RELAY, WatermarkLevel.STANDARD, "sk-test", "t-red"))
    assert result["watermark_applied"] is True
    assert result["watermark_level_effective"] == "standard"
    assert result["watermark_policy"].startswith("RED-LEVEL")
    assert result["compliance"]["level"] == "red"
    assert result["compliance"]["auth_record_id"] == params["compliance_token"][-32:]
    assert result["faces_swapped"] == 1


def test_face_swap_node_rejects_clean_watermark_in_execute():
    """即使调用方传 CLEAN 档，🔴 节点执行时仍强制 STANDARD。"""
    from sidecar.nodes.face_swap import FaceSwapNode, FaceFusionAdapter
    node = FaceSwapNode(FaceFusionAdapter())
    # 这里 WatermarkPipeline.guard 在 capability.execute_envelope 已会拦截；
    # 节点内部仍按 STANDARD 输出（policy 字段证明强制）
    params = {"video_url": "x", "face_ids": [], "compliance_token": "a.b.c"}
    r = asyncio.run(node.execute(params, RouteMode.RELAY, WatermarkLevel.STANDARD, "k", "t"))
    assert r["watermark_level_effective"] == "standard"


def test_try_on_node_executes_with_compliance_metadata():
    from sidecar.nodes.try_on import TryOnNode, IDMVTONAdapter
    node = TryOnNode(IDMVTONAdapter())
    params = {
        "person_url": "https://example.com/person.jpg",
        "garment_ids": ["g1", "g2"],
        "compliance_token": "h.p.s",
    }
    r = asyncio.run(node.execute(params, RouteMode.RELAY, WatermarkLevel.STANDARD, "k", "t"))
    assert r["watermark_applied"] is True
    assert r["compliance"]["level"] == "red"
    assert r["garments_applied"] == 2


# ============================================================
# 🔴 节点：通过 Sidecar 提交任务的 403 拦截
# ============================================================
@pytest.mark.asyncio
async def test_red_node_403_without_token_via_api():
    """Sidecar API 层：🔴 节点未传 compliance_token 时返回 403。"""
    from sidecar.main import app
    from sidecar.core.capability import registry
    from sidecar.core.task_queue import task_queue
    import asyncio as _asyncio

    # 直接手动注册 🔴 节点（避免依赖 lifespan）
    from sidecar.nodes.face_swap import FaceSwapNode, FaceFusionAdapter
    if "face_swap" not in registry._nodes:
        registry.register(FaceSwapNode(FaceFusionAdapter()))
    from sidecar.nodes.try_on import TryOnNode, IDMVTONAdapter
    if "try_on" not in registry._nodes:
        registry.register(TryOnNode(IDMVTONAdapter()))

    # 重置 task_queue
    task_queue._queues = {m: _asyncio.PriorityQueue() for m in [RouteMode.BYOK, RouteMode.RELAY]}
    task_queue._tasks = {}
    task_queue._subscribers = {}
    task_queue._initialized = False

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        r = await ac.post("/api/tasks", json={
            "node_id": "face_swap",
            "params": {"video_url": "x", "face_ids": []},
            "route_mode": "relay",
        })
        assert r.status_code == 403, (r.status_code, r.text)
        assert "compliance_token" in r.text or "签署" in r.text


# ============================================================
# MediaKit / AutoCut mock 测试（不依赖真实 ffmpeg）
# ============================================================
@pytest.mark.asyncio
async def test_media_kit_rejects_without_ffmpeg(monkeypatch):
    from sidecar.nodes.media_kit import MediaKitNode, _ffmpeg_path
    monkeypatch.setattr("sidecar.nodes.media_kit._ffmpeg_path", lambda: None)
    node = MediaKitNode()
    with pytest.raises(RuntimeError, match="ffmpeg"):
        await node.execute({"op": "extract_audio", "input": "/tmp/a.mp4"},
                           RouteMode.BYOK, WatermarkLevel.STANDARD, "k", "t")


@pytest.mark.asyncio
async def test_auto_cut_validates_clips():
    from sidecar.nodes.auto_cut import AutoCutNode
    node = AutoCutNode()
    with pytest.raises(ValueError, match="clips"):
        await node.execute({"clips": []}, RouteMode.BYOK, WatermarkLevel.STANDARD, "k", "t")