"""
M5 端到端：多平台发布 + 真实本地引擎适配器 + 灰度控制。
"""
import asyncio
import os
import pytest

os.environ.setdefault("AI_SQLITE_PATH", "/tmp/m5_test.db")
os.environ.setdefault("AI_DATA_DIR", "/tmp")

from ai_platform_protocol import RouteMode, WatermarkLevel
from sidecar.core.capability import registry
from sidecar.core.rollout import RolloutPolicy, default_rollout, check_min_version


# ============================================================
# 多平台发布
# ============================================================
@pytest.mark.asyncio
async def test_publish_node_single_platform():
    from sidecar.nodes.publish import PublishNode
    from sidecar.core.byok import store_publish_key
    # K04：预存 publish Key
    ref = await store_publish_key("douyin", "fake-app-key")
    node = PublishNode()
    params = {
        "platforms": ["douyin"],
        "video_url": "https://example.com/video.mp4",
        "title": "测试视频",
        "description": "M5 测试",
        "tags": ["AI", "测试"],
        "publish_keys": {"douyin": ref},
    }
    result = await node.execute(params, RouteMode.BYOK, WatermarkLevel.STANDARD, "k", "t")
    assert result["status"] == "success"
    assert len(result["results"]) == 1
    assert result["results"][0]["platform"] == "douyin"
    assert result["results"][0]["status"] == "published"


@pytest.mark.asyncio
async def test_publish_node_multi_platform():
    from sidecar.nodes.publish import PublishNode
    from sidecar.core.byok import store_publish_key
    refs = {p: await store_publish_key(p, f"key-{p}") for p in ["douyin", "kuaishou", "wechat"]}
    node = PublishNode()
    params = {
        "platforms": ["douyin", "kuaishou", "wechat"],
        "video_url": "https://example.com/v.mp4",
        "title": "多平台测试",
        "description": "",
        "tags": [],
        "publish_keys": refs,
    }
    result = await node.execute(params, RouteMode.BYOK, WatermarkLevel.STANDARD, "k", "t")
    assert result["status"] == "success"
    assert len(result["results"]) == 3
    platforms = sorted(r["platform"] for r in result["results"])
    assert platforms == ["douyin", "kuaishou", "wechat"]


@pytest.mark.asyncio
async def test_publish_unsupported_platform_partial():
    from sidecar.nodes.publish import PublishNode
    from sidecar.core.byok import store_publish_key
    ref = await store_publish_key("douyin", "key")
    node = PublishNode()
    params = {
        "platforms": ["douyin", "unknown_platform"],
        "video_url": "x", "title": "", "description": "", "tags": [],
        "publish_keys": {"douyin": ref},
    }
    result = await node.execute(params, RouteMode.BYOK, WatermarkLevel.STANDARD, "k", "t")
    assert result["status"] == "partial"
    assert result["results"][0]["status"] == "published"
    assert result["results"][1]["status"] == "failed"


@pytest.mark.asyncio
async def test_publish_missing_key_reports_failure():
    """K04：未配 Key 的平台应明确报告失败（而非静默 mock 成功）。"""
    from sidecar.nodes.publish import PublishNode
    node = PublishNode()
    params = {
        "platforms": ["douyin"],
        "video_url": "x", "title": "t", "description": "", "tags": [],
        # 故意不传 publish_keys
    }
    result = await node.execute(params, RouteMode.BYOK, WatermarkLevel.STANDARD, "k", "t")
    # 状态为 partial（尝试了），但 results 中各平台标记为 failed 且 key_missing_platforms 标识
    assert result["results"][0]["status"] == "failed"
    assert "未配置 douyin 平台 Key" in result["results"][0]["error"]
    assert "douyin" in result["key_missing_platforms"]


# ============================================================
# 真实本地引擎适配器（mock HTTP 响应）
# ============================================================
@pytest.mark.asyncio
async def test_comfyui_adapter_submit_and_poll(monkeypatch):
    """ComfyUIAdapter：提交 prompt + 轮询历史。"""
    from sidecar.nodes.local_engines import ComfyUIAdapter
    import httpx

    class _MockClient:
        def __init__(self, *a, **kw):
            self.calls = []
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, url, json=None, headers=None):
            self.calls.append(("POST", url, json))
            class R:
                status_code = 200
                def raise_for_status(self): pass
                def json(self): return {"prompt_id": "p-test-1"}
            return R()
        async def get(self, url, headers=None):
            self.calls.append(("GET", url, None))
            class R:
                status_code = 200
                def json(self):
                    if "p-test-1" in url:
                        return {"p-test-1": {"outputs": {"node1": {"images": [{"filename": "out.png"}]}}}}
                    return {}
            return R()

    # Patch httpx.AsyncClient 在 local_engines 模块内
    import sidecar.nodes.local_engines as le
    orig = le.httpx.AsyncClient
    le.httpx.AsyncClient = lambda *a, **kw: _MockClient(*a, **kw)
    try:
        adapter = ComfyUIAdapter(base_url="http://fake")
        result = await adapter.invoke({"workflow": {"3": {"class_type": "KSampler"}}}, api_key="")
        assert result["status"] == "success"
        assert result["prompt_id"] == "p-test-1"
        assert result["images"] == [{"filename": "out.png"}]
    finally:
        le.httpx.AsyncClient = orig


@pytest.mark.asyncio
async def test_facefusion_adapter_call(monkeypatch):
    """FaceFusionAdapter：HTTP POST 到 /face-swap。"""
    from sidecar.nodes.local_engines import FaceFusionAdapter
    import sidecar.nodes.local_engines as le

    class _R:
        status_code = 200
        def raise_for_status(self): pass
        def json(self): return {"output_url": "http://fake/swapped.mp4"}

    class _MockClient:
        def __init__(self, *a, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, url, json=None, headers=None):
            self.url = url
            self.json = json
            return _R()

    orig = le.httpx.AsyncClient
    le.httpx.AsyncClient = lambda *a, **kw: _MockClient(*a, **kw)
    try:
        adapter = FaceFusionAdapter(base_url="http://fake")
        result = await adapter.invoke(
            {"endpoint": "/face-swap", "params": {"target": "x"}, "face_ids": ["f1", "f2"]},
            api_key="",
        )
        assert result["output_url"] == "http://fake/swapped.mp4"
        assert result["faces_swapped"] == 2
    finally:
        le.httpx.AsyncClient = orig


# ============================================================
# 灰度控制
# ============================================================
def test_rollout_bucket_distribution():
    policy = RolloutPolicy()
    buckets = {}
    for uid in range(1000):
        b = policy.bucket_for(f"user-{uid}")
        buckets[b] = buckets.get(b, 0) + 1
    # 桶分布大致符合比例（±10%）
    assert 400 <= buckets.get("control", 0) <= 600
    assert 200 <= buckets.get("experimental", 0) <= 400
    assert 100 <= buckets.get("full", 0) <= 300


def test_rollout_bucket_stability():
    """同一 user_id 多次调用应得相同桶。"""
    policy = RolloutPolicy()
    b1 = policy.bucket_for("user-123")
    b2 = policy.bucket_for("user-123")
    assert b1 == b2


def test_rollout_restricted_feature_gating():
    policy = RolloutPolicy()
    # 不同 user_id 分桶，face_swap 应只在 experimental/full 可见
    seen_enabled = 0
    seen_disabled = 0
    for uid in range(200):
        if policy.is_feature_enabled(f"u-{uid}", "face_swap"):
            seen_enabled += 1
        else:
            seen_disabled += 1
    # 实验桶+全量桶约 50%，控制桶约 50%
    assert 80 <= seen_enabled <= 130, seen_enabled
    assert 70 <= seen_disabled <= 130, seen_disabled


def test_rollout_non_restricted_feature_always_enabled():
    policy = RolloutPolicy()
    for uid in range(100):
        assert policy.is_feature_enabled(f"u-{uid}", "text_gen") is True


def test_check_min_version():
    assert check_min_version("0.3.0", "0.3.0") is True
    assert check_min_version("0.3.1", "0.3.0") is True
    assert check_min_version("0.2.9", "0.3.0") is False
    assert check_min_version("1.0.0", "0.3.0") is True
    # 非法版本字符串容错
    assert check_min_version("invalid", "0.3.0") is True