"""
M1 端到端：4 步短剧流水线跑通 + 重跑/级联失效。
Mock text_gen 节点输出合法 JSON。
"""
import asyncio
import os
import pytest

# 在 fixture 跑之前先设置隔离路径；项目模型从 dataclass 导入
os.environ.setdefault("AI_SQLITE_PATH", "/tmp/m1_test.db")
os.environ.setdefault("AI_DATA_DIR", "/tmp")

from ai_platform_protocol import RouteMode, WatermarkLevel
from sidecar.core.capability import registry
from sidecar.core.orchestrator import PipelineOrchestrator
from sidecar.core.project_store import Project, ProjectStore
from sidecar.nodes.providers import DeepSeekAdapter


class _JsonAdapter(DeepSeekAdapter):
    """按 prompt 内容路由输出不同 JSON，对应 outline/mainline/novel/storyboard 四步。"""
    def __init__(self):
        super().__init__(api_base="http://fake")

    async def invoke(self, payload, api_key, *, timeout=60):
        msgs = payload.get("messages", [])
        text = msgs[0]["content"] if msgs else ""
        if "整体大纲" in text:
            content = '{"theme":"逆袭爽剧","hook":"主角反杀","arc":"三幕","episode_count":200,"character_archetypes":["主角","反派"]}'
        elif "故事圣经" in text:
            content = '{"narrative_promise":"承诺","tone":"热血","audience":"年轻男性","world_rules":{"a":1},"power_system":{"b":2},"factions":["秦","东瀛"]}'
        elif "撰写第" in text and "正文" in text:
            content = '{"title":"第1集","synopsis":"开篇","body":"故事正文...","climax_beat":"第一波爽点"}'
        elif "镜头列表" in text or "拆解为镜头列表" in text:
            content = '{"shots":[{"index":1,"shot_type":"中","camera_movement":"推","description":"主角登场","dialogue":"...","emotion":"紧张"},{"index":2,"shot_type":"特","camera_movement":"固","description":"眼神特写","dialogue":"...","emotion":"锐利"}]}'
        else:
            content = '{"note":"generic","prompt_prefix":""}'
        # 把 prompt 前 30 字符放入 output，便于 debug
        return {
            "choices": [{"message": {"content": content}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
        }


@pytest.fixture
async def orch():
    store = ProjectStore("/tmp/m1_test.db")
    await store.init()
    # 清表
    import aiosqlite
    async with aiosqlite.connect("/tmp/m1_test.db") as db:
        await db.execute("DELETE FROM step_artifact")
        await db.execute("DELETE FROM book_bible")
        await db.execute("DELETE FROM project")
        await db.commit()
    p = Project(id="p-m1-test", title="测试短剧")
    p = await store.create(p)
    await store.set_bible(p.id, {"theme": "测试", "factions": ["A", "B"]})

    # 手动注册 text_gen 节点（不依赖 lifespan）
    from sidecar.nodes.text_gen import TextGenNode
    from sidecar.core.byok import store_key
    await store_key("fake-ref", "sk-fake")

    node = registry.get("text_gen")
    if node is None:
        registry.register(TextGenNode(_JsonAdapter()))
        node = registry.get("text_gen")
    original_adapter = node.adapter
    node.adapter = _JsonAdapter()

    yield PipelineOrchestrator.from_yaml(store), p.id, store

    # 还原
    node.adapter = original_adapter


@pytest.mark.asyncio
async def test_pipeline_full_run(orch):
    orch_obj, pid, store = orch
    results = await orch_obj.run_pipeline(pid, RouteMode.BYOK, WatermarkLevel.STANDARD, "fake-ref")
    # M2 起流水线包含 8 步；M3 起包含 10 步
    assert len(results) == 10, [(r.step_name, r.error) for r in results]
    assert [r.step_name for r in results] == [
        "outline", "mainline", "novel", "storyboard",
        "characters", "scenes", "props", "keyframes", "prompts", "output",
    ]
    for r in results:
        assert r.status == "success", (r.step_name, r.error)

    outline = await store.get_artifact(pid, "outline")
    mainline = await store.get_artifact(pid, "mainline")
    novel = await store.get_artifact(pid, "novel")
    storyboard = await store.get_artifact(pid, "storyboard")
    assert outline["content"]["theme"] == "逆袭爽剧"
    assert "narrative_promise" in mainline["content"]
    assert novel["content"]["title"] == "第1集"
    assert len(storyboard["content"]["shots"]) == 2


@pytest.mark.asyncio
async def test_rerun_cascade_invalidate(orch):
    orch_obj, pid, store = orch
    # 1) 整条流水线跑通
    await orch_obj.run_pipeline(pid, RouteMode.BYOK, WatermarkLevel.STANDARD, "fake-ref")
    assert await store.get_artifact(pid, "storyboard") is not None

    # 2) 重跑 outline —— 下游应被级联失效
    r = await orch_obj.run_step(pid, "outline", RouteMode.BYOK, WatermarkLevel.STANDARD, "fake-ref")
    assert r.status == "success"
    assert (await store.get_artifact(pid, "outline")) is not None
    assert (await store.get_artifact(pid, "mainline")) is None
    assert (await store.get_artifact(pid, "novel")) is None
    assert (await store.get_artifact(pid, "storyboard")) is None


@pytest.mark.asyncio
async def test_safe_parse_json_handles_fences():
    from sidecar.core.orchestrator import PipelineOrchestrator
    assert PipelineOrchestrator._safe_parse_json("```json\n{\"a\":1}\n```") == {"a": 1}
    assert PipelineOrchestrator._safe_parse_json("no json") is None
    assert PipelineOrchestrator._safe_parse_json('prefix {"k":[1,2]} suffix') == {"k": [1, 2]}
    assert PipelineOrchestrator._safe_parse_json('外层 {"a":1} 尾缀') == {"a": 1}