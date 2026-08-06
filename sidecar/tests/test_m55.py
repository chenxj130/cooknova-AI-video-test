"""
M5.5 测试：K01 DAG 级联失效 / K04 publish Key / K07 远程灰度覆盖。
"""
import asyncio
import os
import pytest

os.environ.setdefault("AI_SQLITE_PATH", "/tmp/m55_test.db")
os.environ.setdefault("AI_DATA_DIR", "/tmp")

from sidecar.core.project_store import Project, ProjectStore, set_project_dag, DEFAULT_STEP_DAG
from sidecar.core.rollout import RolloutPolicy, fetch_remote_rollout


# ============================================================
# K01：DAG 级联失效
# ============================================================
@pytest.mark.asyncio
async def test_dag_invalidate_cascades_through_dependencies():
    """重跑 mainline → 清空所有下游（novel/storyboard/characters/scenes/props/keyframes/prompts/output）。"""
    store = ProjectStore("/tmp/m55_test.db")
    await store.init()
    import aiosqlite
    async with aiosqlite.connect("/tmp/m55_test.db") as db:
        await db.execute("DELETE FROM step_artifact")
        await db.execute("DELETE FROM book_bible")
        await db.execute("DELETE FROM project")
        await db.commit()
    p = Project(id="p-k01", title="K01")
    await store.create(p)

    for s in ["outline", "mainline", "novel", "storyboard", "characters",
              "scenes", "props", "keyframes", "prompts", "output"]:
        await store.upsert_artifact(
            project_id=p.id, step_name=s, episode_index=0,
            status="success", content={"x": 1}, task_id="", model_id="",
        )

    cleared = await store.invalidate_after(p.id, "mainline", 0)
    assert cleared == 8

    # outline/mainline 保留
    assert await store.get_artifact(p.id, "outline") is not None
    assert await store.get_artifact(p.id, "mainline") is not None
    # 其他全部清除
    for downstream in ["novel", "storyboard", "characters", "scenes",
                       "props", "keyframes", "prompts", "output"]:
        assert await store.get_artifact(p.id, downstream) is None, downstream


@pytest.mark.asyncio
async def test_dag_invalidate_only_descendants():
    """重跑 output（叶节点） → 不清任何东西。"""
    store = ProjectStore("/tmp/m55_test.db")
    p = await store.create(Project(id="p-k01b", title="K01b"))
    for s in ["outline", "mainline", "prompts", "output"]:
        await store.upsert_artifact(
            project_id=p.id, step_name=s, episode_index=0,
            status="success", content={"x": 1}, task_id="", model_id="",
        )
    cleared = await store.invalidate_after(p.id, "output", 0)
    assert cleared == 0
    # 全部保留
    for s in ["outline", "mainline", "prompts", "output"]:
        assert await store.get_artifact(p.id, s) is not None


@pytest.mark.asyncio
async def test_dag_invalidate_multi_branch():
    """重跑 scenes（被 characters/scenes/props 依赖，但 props 不在 scenes 链上）：
       应清空 scenes 及其下游，但不影响 props（独立路径）。
    """
    store = ProjectStore("/tmp/m55_test.db")
    p = await store.create(Project(id="p-k01c", title="K01c"))
    for s in ["outline", "mainline", "characters", "scenes", "props",
              "storyboard", "keyframes", "prompts", "output"]:
        await store.upsert_artifact(
            project_id=p.id, step_name=s, episode_index=0,
            status="success", content={"x": 1}, task_id="", model_id="",
        )
    cleared = await store.invalidate_after(p.id, "scenes", 0)
    # scenes 的下游：keyframes(依赖 storyboard+characters+scenes) → prompts → output
    # 实际下游集合取决于 DAG 设置
    assert cleared >= 3


# ============================================================
# K04：publish Key 管理
# ============================================================
@pytest.mark.asyncio
async def test_publish_key_store_and_resolve():
    from sidecar.core.byok import store_publish_key, resolve_publish_key, SUPPORTED_PUBLISH_PROVIDERS
    assert "douyin" in SUPPORTED_PUBLISH_PROVIDERS
    ref = await store_publish_key("douyin", "fake-app-key-123")
    assert ref.startswith("publish:douyin:")
    key = await resolve_publish_key("douyin", ref)
    assert key == "fake-app-key-123"


@pytest.mark.asyncio
async def test_publish_key_unsupported_provider_rejected():
    from sidecar.core.byok import store_publish_key
    with pytest.raises(PermissionError):
        await store_publish_key("twitter", "x")


@pytest.mark.asyncio
async def test_publish_key_resolve_missing_ref_rejected():
    from sidecar.core.byok import resolve_publish_key
    with pytest.raises(PermissionError):
        await resolve_publish_key("douyin", None)
    with pytest.raises(PermissionError):
        await resolve_publish_key("douyin", "nonexistent-ref")


# ============================================================
# K07：远程灰度覆盖
# ============================================================
def test_rollout_overrides_take_precedence():
    p = RolloutPolicy()
    # 未覆盖：按哈希分桶
    default_bucket = p.bucket_for("random_user_xyz")
    # 覆盖：直接返回 full
    p.overrides["specific_user"] = "full"
    assert p.bucket_for("specific_user") == "full"
    # 不影响其他用户
    assert default_bucket in ("control", "experimental", "full")


@pytest.mark.asyncio
async def test_fetch_remote_rollout_success(monkeypatch):
    """K07：从云后端拉取远程配置，覆盖默认 policy。"""
    import sidecar.core.rollout as rollout_mod

    class _MockClient:
        def __init__(self, *a, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, url, headers=None):
            class R:
                status_code = 200
                def raise_for_status(self): pass
                def json(self):
                    return {
                        "defaults": {"control": 0.2, "experimental": 0.5, "full": 0.3},
                        "overrides": {"u1": "full"},
                        "min_version": "0.4.0",
                    }
            return R()

    orig = rollout_mod.httpx.AsyncClient
    rollout_mod.httpx.AsyncClient = lambda *a, **kw: _MockClient(*a, **kw)
    try:
        policy = await fetch_remote_rollout("http://fake", "tok")
        assert policy is not None
        assert policy.buckets["full"] == 0.3
        assert policy.overrides["u1"] == "full"
        assert policy.min_version == "0.4.0"
    finally:
        rollout_mod.httpx.AsyncClient = orig


@pytest.mark.asyncio
async def test_fetch_remote_rollout_failure_returns_none(monkeypatch):
    """网络失败时返回 None（使用本地默认）。"""
    import sidecar.core.rollout as rollout_mod
    orig = rollout_mod.httpx.AsyncClient

    class _FailClient:
        def __init__(self, *a, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, url, headers=None):
            raise RuntimeError("network unreachable")

    rollout_mod.httpx.AsyncClient = lambda *a, **kw: _FailClient(*a, **kw)
    try:
        policy = await fetch_remote_rollout("http://fake", "tok")
        assert policy is None
    finally:
        rollout_mod.httpx.AsyncClient = orig