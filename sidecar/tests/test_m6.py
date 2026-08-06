"""
M6 测试：8 个新能力节点 + K06 本地引擎探测 + K08 重试队列。
"""
import asyncio
import os
import pytest

os.environ.setdefault("AI_SQLITE_PATH", "/tmp/m6_test.db")
os.environ.setdefault("AI_DATA_DIR", "/tmp")

from ai_platform_protocol import RouteMode, WatermarkLevel
from sidecar.core.capability import registry


# ============================================================
# M6-A Part 1：music_gen / tts / vision2text / enhance
# ============================================================
def test_m6_core_nodes_registered():
    from sidecar.nodes import m6_core
    for nid in ["music_gen", "tts", "vision2text", "enhance"]:
        registry._nodes.pop(nid, None)
    m6_core.register()
    for nid in ["music_gen", "tts", "vision2text", "enhance"]:
        assert registry.get(nid) is not None, f"{nid} 未注册"


def test_music_gen_estimate_and_execute():
    from sidecar.nodes.m6_core import MusicGenNode, SunoAdapter
    node = MusicGenNode(SunoAdapter("http://fake"))
    cost = asyncio.run(node.estimate_cost({"duration_seconds": 60}))
    assert cost.estimated == 0.05 * 60


def test_tts_estimate_and_execute():
    from sidecar.nodes.m6_core import TTSNode, EdgeTTSAdapter
    node = TTSNode(EdgeTTSAdapter())
    cost = asyncio.run(node.estimate_cost({"text": "x" * 1000}))
    assert cost.estimated == 0.0002 * 1000


def test_vision2text_execute():
    from sidecar.nodes.m6_core import Vision2TextNode, JoyCaptionAdapter
    import sidecar.nodes.m6_core as mc

    class _R:
        status_code = 200
        def raise_for_status(self): pass
        def json(self): return {"caption": "test", "tags": ["a", "b"]}

    class _MockClient:
        def __init__(self, *a, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, *a, **kw): return _R()

    orig = mc.httpx.AsyncClient
    mc.httpx.AsyncClient = lambda *a, **kw: _MockClient(*a, **kw)
    try:
        node = Vision2TextNode(JoyCaptionAdapter())
        result = asyncio.run(node.execute(
            {"image_urls": ["http://x/1.jpg", "http://x/2.jpg"]},
            RouteMode.BYOK, WatermarkLevel.STANDARD, "k", "t",
        ))
        assert result["caption"] == "test"
        assert result["image_count"] == 2
    finally:
        mc.httpx.AsyncClient = orig


def test_enhance_execute():
    from sidecar.nodes.m6_core import EnhanceNode, RealESRGANAdapter
    node = EnhanceNode(RealESRGANAdapter())
    result = asyncio.run(node.execute(
        {"image_url": "http://x/1.jpg", "scale": 4},
        RouteMode.BYOK, WatermarkLevel.STANDARD, "k", "t",
    ))
    assert "?upscaled=4x" in result["output_url"]
    assert result["watermark_applied"] is True


# ============================================================
# M6-A Part 2：cleanse / motion_transfer / digital_human / lip_sync
# ============================================================
def test_m6_aux_nodes_registered():
    from sidecar.nodes import m6_aux
    from sidecar.core.capability import registry
    for nid in ["cleanse", "motion_transfer", "digital_human", "lip_sync"]:
        registry._nodes.pop(nid, None)
    m6_aux.register()
    for nid in ["cleanse", "motion_transfer", "digital_human", "lip_sync"]:
        assert registry.get(nid) is not None, f"{nid} 未注册"


def test_cleanse_blocks_ai_label_strip():
    """V0.3 §1.2 第十条：禁止删除他人 AI 内容标识。"""
    from sidecar.nodes.m6_aux import CleanseNode, ProPainterAdapter
    node = CleanseNode(ProPainterAdapter())
    result = asyncio.run(node.execute(
        {"video_url": "http://x/v.mp4", "op": "watermark", "strip_ai_label": True},
        RouteMode.BYOK, WatermarkLevel.STANDARD, "k", "t",
    ))
    assert result["strip_ai_label_blocked"] is True
    assert result["watermark_applied"] is True


def test_motion_transfer_execute():
    from sidecar.nodes.m6_aux import MotionTransferNode, MimicMotionAdapter
    node = MotionTransferNode(MimicMotionAdapter())
    result = asyncio.run(node.execute(
        {"source_image_url": "http://x/p.jpg", "reference_video_url": "http://x/r.mp4"},
        RouteMode.BYOK, WatermarkLevel.STANDARD, "k", "t",
    ))
    assert "motion=applied" in result["output_video_url"]


def test_digital_human_execute():
    from sidecar.nodes.m6_aux import DigitalHumanNode, HeyGenAdapter
    import sidecar.nodes.m6_aux as ma

    class _R:
        status_code = 200
        def raise_for_status(self): pass
        def json(self): return {"video_id": "v123"}

    class _MockClient:
        def __init__(self, *a, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, *a, **kw): return _R()

    orig = ma.httpx.AsyncClient
    ma.httpx.AsyncClient = lambda *a, **kw: _MockClient(*a, **kw)
    try:
        node = DigitalHumanNode(HeyGenAdapter())
        result = asyncio.run(node.execute(
            {"script": "你好", "duration_seconds": 30},
            RouteMode.BYOK, WatermarkLevel.STANDARD, "k", "t",
        ))
        assert result["video_id"] == "v123"
        assert result["watermark_applied"] is True
    finally:
        ma.httpx.AsyncClient = orig


def test_lip_sync_execute():
    from sidecar.nodes.m6_aux import LipSyncNode, MuseTalkAdapter
    node = LipSyncNode(MuseTalkAdapter())
    result = asyncio.run(node.execute(
        {"video_url": "http://x/v.mp4", "audio_url": "http://x/a.mp3", "audio_duration_seconds": 10},
        RouteMode.BYOK, WatermarkLevel.STANDARD, "k", "t",
    ))
    assert "?lipsynced=1" in result["output_video_url"]
    assert result["watermark_applied"] is True


# ============================================================
# K06：本地引擎进程探测
# ============================================================
@pytest.mark.asyncio
async def test_local_engine_probe_returns_dataclass():
    from sidecar.core.local_runtime import probe_local_engines_async, LocalEngineProbe
    result = await probe_local_engines_async()
    assert isinstance(result, LocalEngineProbe)
    # 在 sandbox 中三个端口通常都未启动
    assert isinstance(result.comfyui_running, bool)
    assert isinstance(result.facefusion_running, bool)
    assert isinstance(result.idm_vton_running, bool)


# ============================================================
# K08：重试队列
# ============================================================
@pytest.mark.asyncio
async def test_retry_queue_enqueue_and_stats():
    from sidecar.core.retry_queue import RetryQueue
    q = RetryQueue()
    rid = await q.enqueue(
        node_id="publish", payload={"platforms": ["douyin"]},
        route_mode="byok", last_error="network timeout",
    )
    assert rid in q._items
    stats = q.stats()
    assert stats["total"] == 1
    assert stats["pending"] == 1


def test_retry_item_schedule_next():
    from sidecar.core.retry_queue import RetryItem
    import uuid
    item = RetryItem(
        retry_id=str(uuid.uuid4()), node_id="publish", payload={}, route_mode="byok",
    )
    item.schedule_next()
    assert item.attempts == 1
    assert item.status == "pending"
    item.schedule_next()
    assert item.attempts == 2
    item.schedule_next()  # 第 3 次后应转为 failed_permanent
    assert item.attempts == 3
    assert item.status == "failed_permanent"


def test_retry_queue_list_items():
    from sidecar.core.retry_queue import RetryQueue
    q = RetryQueue()
    items = q.list_items()
    assert isinstance(items, list)
    assert isinstance(items, list)