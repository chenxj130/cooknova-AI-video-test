"""
端到端 BYOK 演示链路（M0 Step 5）：
  提交 text_gen 任务 → 等待 success → 断言返回含水印与隐式标识。
Mock Provider Adapter 注入以避免真实依赖。
"""
import asyncio
import pytest
from httpx import ASGITransport, AsyncClient

from ai_platform_protocol import ComplianceLevel, NodeInfo, RouteMode, WatermarkLevel
from sidecar.core.capability import CapabilityNode, CostEstimate, registry
from sidecar.nodes.providers import DeepSeekAdapter


class _FakeAdapter(DeepSeekAdapter):
    def __init__(self):
        super().__init__(api_base="http://fake")

    async def invoke(self, payload, api_key, *, timeout=60):
        return {
            "choices": [{"message": {"content": "你好，世界！"}}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 6, "total_tokens": 18},
        }


def _swap_text_gen_to_fake() -> None:
    """替换已注册 text_gen 节点的 adapter。必须在 lifespan 触发注册后调用。"""
    node = registry.get("text_gen")
    assert node is not None, "lifespan 未注册 text_gen"
    node.adapter = _FakeAdapter()  # type: ignore[attr-defined]


@pytest.mark.asyncio
async def test_byok_text_gen_end_to_end():
    from sidecar.main import app
    from sidecar.core.config import settings
    settings.sqlite_path = settings.data_dir / "test_e2e.db"
    async with app.router.lifespan_context(app):
        _swap_text_gen_to_fake()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            r = await ac.post("/api/auth/byok", json={"provider": "deepseek", "api_key": "sk-fake"})
            assert r.status_code == 200, r.text
            ref = r.json()["byok_key_ref"]

            r = await ac.post("/api/tasks", json={
                "node_id": "text_gen",
                "params": {"prompt": "说一个关于春天的笑话", "max_tokens": 64},
                "route_mode": "byok",
                "byok_key_ref": ref,
                "watermark_level": "standard",
            })
            assert r.status_code == 200, r.text
            task_id = r.json()["task"]["id"]

            final = None
            for _ in range(60):
                await asyncio.sleep(0.1)
                r = await ac.get(f"/api/tasks/{task_id}")
                t = r.json()
                if t["status"] in {"success", "failed", "canceled"}:
                    final = t
                    break
            assert final is not None, "no final state"
            assert final["status"] == "success", final
            result = final["result"]
            assert "【AI生成·本平台出品】" in result["text"]
            meta = result["implicit_metadata"]
            assert meta["ai_generated"] is True
            assert meta["compliance"] == "green"
            assert meta["watermark_level"] == "standard"
            assert meta["standard"] == "GB 45438-2025-compatible"


@pytest.mark.asyncio
async def test_red_node_requires_token():
    """注册一个红级能力，确认未传令牌时 403。"""
    from sidecar.main import app

    class _RedNode(CapabilityNode):
        info = NodeInfo(
            node_id="red_demo", title="🔴 Demo",
            compliance=ComplianceLevel.RED,
            supports_byok=True, supports_relay=True, requires_token=True,
        )
        async def execute(self, *a, **kw): return {"text": "should-not-run"}
        async def estimate_cost(self, params): return CostEstimate("x", "x", 0, "x", 0)

    registry.register(_RedNode())
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            r = await ac.post("/api/tasks", json={
                "node_id": "red_demo", "params": {}, "route_mode": "byok",
            })
            assert r.status_code == 403
            assert "compliance_token" in r.text.lower() or "签署" in r.text
    finally:
        registry._nodes.pop("red_demo", None)


@pytest.mark.asyncio
async def test_watermark_clean_blocked_for_red():
    from sidecar.core.compliance import WatermarkPipeline
    with pytest.raises(PermissionError):
        WatermarkPipeline.guard(WatermarkLevel.CLEAN, ComplianceLevel.RED)