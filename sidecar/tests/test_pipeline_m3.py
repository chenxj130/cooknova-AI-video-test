"""
M3 端到端：image_executor + video_executor + 10 步流水线完整跑通。
"""
import asyncio
import json
import os
import pytest

os.environ.setdefault("AI_SQLITE_PATH", "/tmp/m3_test.db")
os.environ.setdefault("AI_DATA_DIR", "/tmp")

from ai_platform_protocol import RouteMode, WatermarkLevel
from sidecar.core.byok import store_key
from sidecar.core.capability import registry
from sidecar.core.executor import execute_image_step, execute_video_step
from sidecar.core.orchestrator import PipelineOrchestrator
from sidecar.core.project_store import Project, ProjectStore
from sidecar.nodes.providers import DeepSeekAdapter


class _TextAdapter(DeepSeekAdapter):
    """按 prompt 内容路由到对应 JSON 输出。"""
    def __init__(self):
        super().__init__(api_base="http://fake")

    async def invoke(self, payload, api_key, *, timeout=60):
        text = (payload.get("messages") or [{"content": ""}])[0]["content"]
        if "整体大纲" in text:
            content = '{"theme":"逆袭爽剧","hook":"反杀","arc":"三幕","episode_count":200,"character_archetypes":["主角"]}'
        elif "故事圣经" in text:
            content = '{"narrative_promise":"承诺","tone":"热血","audience":"年轻男性","world_rules":{"a":1},"power_system":{"b":2},"factions":["秦","东瀛"]}'
        elif "撰写第" in text and "正文" in text:
            content = '{"title":"第1集","synopsis":"开篇","body":"故事正文...","climax_beat":"爽点"}'
        elif "镜头列表" in text or "拆解为镜头列表" in text:
            content = json.dumps({"shots": [
                {"index":1, "shot_type":"中", "camera_movement":"推", "description":"主角登场",
                 "dialogue":"...", "emotion":"紧张", "characters":["char_yingzheng"]},
                {"index":2, "shot_type":"特", "camera_movement":"固", "description":"眼神特写",
                 "dialogue":"...", "emotion":"锐利", "characters":["char_yingzheng"]},
            ]}, ensure_ascii=False)
        elif "主要角色清单" in text:
            content = json.dumps({"characters": [{"id":"char_yingzheng","name":"嬴政","role":"protagonist","appearance":"中年帝王","costume":"玄色龙袍","personality":"雄才大略","signature_item":"传国玉玺"}]}, ensure_ascii=False)
        elif "主要场景清单" in text:
            content = json.dumps({"scenes": [{"id":"scene_xianyang","name":"咸阳宫","location":"秦都","time_period":"秦代","atmosphere":"威严","key_features":["宫殿"],"color_tone":"暖金"}]}, ensure_ascii=False)
        elif "主要道具清单" in text:
            content = json.dumps({"props": [{"id":"prop_jade","name":"传国玉玺","category":"法器","owner_character":"char_yingzheng","description":"秦帝信物","visual_feature":"白玉雕龙"}]}, ensure_ascii=False)
        elif "生成关键帧的 ImageGen" in text or "ImageGen 调用参数列表" in text:
            content = json.dumps({"shots": [
                {"image_prompt":"cinematic, xianyang palace, emperor walking","negative_prompt":"blurry",
                 "reference_images":[{"role":"character","character_id":"char_yingzheng","weight":0.85}],
                 "consistency_strategy":"ip_adapter_plus"},
                {"image_prompt":"cinematic, xianyang, eyes closeup","negative_prompt":"blurry",
                 "reference_images":[{"role":"character","character_id":"char_yingzheng","weight":0.85}],
                 "consistency_strategy":"ip_adapter_plus"},
            ]}, ensure_ascii=False)
        elif "视频模型提示词清单" in text:
            content = json.dumps({"prompts": [
                {"shot_index":1,"duration_seconds":4,"prompt":"cinematic, xianyang","camera_motion":"push","emotion":"majestic"},
                {"shot_index":2,"duration_seconds":3,"prompt":"cinematic, eyes","camera_motion":"static","emotion":"sharp"},
            ]}, ensure_ascii=False)
        elif "成片清单" in text or "汇总本集" in text:
            content = json.dumps({"summary": {"shot_count":2,"total_duration_estimate":7,"characters_count":1,"scenes_count":1}}, ensure_ascii=False)
        else:
            content = '{"note":"generic"}'
        return {"choices":[{"message":{"content":content}}],
                "usage":{"prompt_tokens":100,"completion_tokens":50,"total_tokens":150}}


class _VideoAdapter:
    def __init__(self):
        self.calls = []
    async def invoke(self, payload, api_key, *, timeout=60):
        self.calls.append(payload)
        return {"task_id":f"kling-{len(self.calls)}", "status":"success",
                "videos":[{"url":f"http://fake/vid-{len(self.calls)}.mp4"}]}


class _ImageAdapter:
    def __init__(self):
        self.calls = []
    async def invoke(self, payload, api_key, *, timeout=60):
        self.calls.append(payload)
        return {"data":[{"url":f"http://fake/img-{len(self.calls)}.png"}]}


# 已兼容（无需重复）


class _MockKlingAdapter:
    """满足 KlingAdapter 协议（submit/poll/invoke 即可），用 video_adapter 模拟。"""
    def __init__(self, video_adapter):
        self.video_adapter = video_adapter
        self.mode = "std"
    async def submit(self, payload, api_key, *, timeout=60):
        return f"submit-{id(payload)}"
    async def poll(self, task_id, api_key, *, timeout=10):
        return {"data": {"status": "succeed", "videos": [{"url": f"http://fake/{task_id}.mp4"}]}}
    async def invoke(self, payload, api_key, *, timeout=60):
        return await self.video_adapter.invoke(payload, api_key, timeout=timeout)


@pytest.fixture
async def env():
    store = ProjectStore("/tmp/m3_test.db")
    await store.init()
    import aiosqlite
    async with aiosqlite.connect("/tmp/m3_test.db") as db:
        await db.execute("DELETE FROM step_artifact")
        await db.execute("DELETE FROM book_bible")
        await db.execute("DELETE FROM project")
        await db.commit()
    p = Project(id="p-m3-test", title="M3 测试")
    p = await store.create(p)
    await store.set_bible(p.id, {"theme":"测试"})
    await store_key("fake-ref", "sk-fake")

    from sidecar.nodes.text_gen import TextGenNode
    from sidecar.nodes.image_gen import ImageGenNode
    from sidecar.nodes.video_gen import VideoGenNode, KlingAdapter

    text_node = registry.get("text_gen")
    if text_node is None:
        registry.register(TextGenNode(_TextAdapter()))
        text_node = registry.get("text_gen")
    original_text = text_node.adapter
    text_node.adapter = _TextAdapter()

    image_adapter = _ImageAdapter()
    img_node = registry.get("image_gen")
    if img_node is None:
        registry.register(ImageGenNode(image_adapter, provider_name="jimeng"))
        img_node = registry.get("image_gen")
    else:
        original_img = img_node.adapter
        img_node.adapter = image_adapter

    video_adapter = _VideoAdapter()
    vid_node = registry.get("video_gen")
    if vid_node is None:
        # 用 _MockKlingAdapter 注入 video_adapter
        kling = _MockKlingAdapter(video_adapter)
        registry.register(VideoGenNode(kling))
        vid_node = registry.get("video_gen")
        original_vid = None
    else:
        original_vid = vid_node.adapter
        vid_node.adapter = _MockKlingAdapter(video_adapter)

    yield PipelineOrchestrator.from_yaml(store), p.id, store, image_adapter, video_adapter

    text_node.adapter = original_text
    if original_img is not None:
        img_node.adapter = original_img
    if original_vid is not None:
        vid_node.adapter = original_vid


@pytest.mark.asyncio
async def test_pipeline_10_step_full_run(env):
    orch_obj, pid, store, img_adapter, vid_adapter = env
    results = await orch_obj.run_pipeline(pid, RouteMode.BYOK, WatermarkLevel.STANDARD, "fake-ref")
    names = [r.step_name for r in results]
    # 10 步：outline/mainline/novel/storyboard/characters/scenes/props/keyframes/prompts/output
    expected = ["outline","mainline","novel","storyboard","characters","scenes","props","keyframes","prompts","output"]
    assert names == expected, names
    for r in results:
        assert r.status == "success", (r.step_name, r.error)

    # 验证每个步骤产物
    for step in expected:
        a = await store.get_artifact(pid, step)
        assert a is not None, f"missing artifact: {step}"


@pytest.mark.asyncio
async def test_image_executor_auto(env):
    orch_obj, pid, store, img_adapter, vid_adapter = env
    # 1) 跑 LLM 流水线（含 keyframes）
    await orch_obj.run_pipeline(pid, RouteMode.BYOK, WatermarkLevel.STANDARD, "fake-ref")

    # 2) 调 image_executor
    result = await execute_image_step(pid, 0, RouteMode.BYOK, WatermarkLevel.STANDARD, "fake-ref", store=store)
    assert result["status"] == "success"
    assert len(result["shots"]) == 2  # 两个分镜镜头
    assert img_adapter.calls and len(img_adapter.calls) == 2

    # 验证调用 payload 含 IP-Adapter 字段（jimeng 软降级：reference 拼到 prompt）
    payload = img_adapter.calls[0]
    assert "char_yingzheng" in payload["prompt"]
    assert payload["n"] == 1

    # 3) 验证产物入库
    artifact = await store.get_artifact(pid, "keyframe_images")
    assert artifact is not None
    assert len(artifact["content"]["shots"]) == 2


@pytest.mark.asyncio
async def test_video_executor_auto_with_first_frame(env):
    orch_obj, pid, store, img_adapter, vid_adapter = env
    # 1) LLM 流水线
    await orch_obj.run_pipeline(pid, RouteMode.BYOK, WatermarkLevel.STANDARD, "fake-ref")
    # 2) image_executor 先生成图
    await execute_image_step(pid, 0, RouteMode.BYOK, WatermarkLevel.STANDARD, "fake-ref", store=store)

    # 3) video_executor
    result = await execute_video_step(pid, 0, RouteMode.BYOK, WatermarkLevel.STANDARD, "fake-ref", store=store)
    assert result["status"] == "success"
    assert len(result["clips"]) == 2
    assert len(vid_adapter.calls) == 2

    # 验证 video 调用绑定了首帧图（image2video）
    payload = vid_adapter.calls[0]
    assert "image" in payload
    assert payload["image"].startswith("http://fake/img-")
    assert payload["duration_seconds"] in (3, 4)

    # 4) 产物入库
    artifact = await store.get_artifact(pid, "video_clips")
    assert artifact is not None
    assert len(artifact["content"]["clips"]) == 2


@pytest.mark.asyncio
async def test_video_gen_node_basic(env):
    """VideoGen 节点直接调用：覆盖可灵 API 路径。"""
    from sidecar.core.capability import registry as _reg
    node = _reg.get("video_gen")
    assert node is not None
    cost = await node.estimate_cost({"duration_seconds": 5})
    assert cost.estimated == 0.65 * 5
    assert cost.unit == "second"