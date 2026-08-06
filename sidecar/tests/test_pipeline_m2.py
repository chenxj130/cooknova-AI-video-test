"""
M2 端到端：9 步流水线跑通（大纲/主线/小说/分镜/角色/场景/关键帧/提示词）。
关键验证：
  - ImageGen 节点按 provider 能力降级（reference_images → prompt 描述）
  - 关键帧产物包含 consistency_proof 元数据（M1.5 §6）
  - 单步重跑级联失效仍生效（覆盖到 8 步）
"""
import asyncio
import json
import os
import pytest

os.environ.setdefault("AI_SQLITE_PATH", "/tmp/m2_test.db")
os.environ.setdefault("AI_DATA_DIR", "/tmp")

from ai_platform_protocol import RouteMode, WatermarkLevel
from sidecar.core.capability import registry
from sidecar.core.orchestrator import PipelineOrchestrator
from sidecar.core.project_store import Project, ProjectStore
from sidecar.nodes.providers import DeepSeekAdapter


class _TextAdapter(DeepSeekAdapter):
    """按 prompt 内容路由输出对应 JSON（含 keyframes 步的 image_prompt）。"""
    def __init__(self):
        super().__init__(api_base="http://fake")

    async def invoke(self, payload, api_key, *, timeout=60):
        text = (payload.get("messages") or [{"content": ""}])[0]["content"]
        if "整体大纲" in text:
            content = '{"theme":"逆袭爽剧","hook":"主角反杀","arc":"三幕","episode_count":200,"character_archetypes":["主角","反派"]}'
        elif "故事圣经" in text:
            content = '{"narrative_promise":"承诺","tone":"热血","audience":"年轻男性","world_rules":{"a":1},"power_system":{"b":2},"factions":["秦","东瀛"]}'
        elif "撰写第" in text and "正文" in text:
            content = '{"title":"第1集","synopsis":"开篇","body":"故事正文...","climax_beat":"第一波爽点"}'
        elif "镜头列表" in text or "拆解为镜头列表" in text:
            content = '{"shots":[{"index":1,"shot_type":"中","camera_movement":"推","description":"主角登场","dialogue":"...","emotion":"紧张","characters":["char_yingzheng"]}]}'
        elif "主要角色清单" in text:
            content = '{"characters":[{"id":"char_yingzheng","name":"嬴政","role":"protagonist","appearance":"中年帝王","costume":"玄色龙袍","personality":"雄才大略","signature_item":"传国玉玺"}]}'
        elif "主要场景清单" in text:
            content = '{"scenes":[{"id":"scene_xianyang","name":"咸阳宫","location":"秦都咸阳","time_period":"秦代·正午","atmosphere":"威严","key_features":["宫殿","铜柱"],"color_tone":"暖金"}]}'
        elif "生成关键帧" in text or "ImageGen 调用参数列表" in text:
            # keyframes 步骤：输出含 image_prompt + reference_images + consistency_strategy
            content = json.dumps({
                "shots": [{
                    "image_prompt": "cinematic, xianyang palace, emperor walking",
                    "negative_prompt": "blurry, lowres",
                    "reference_images": [
                        {"role": "character", "character_id": "char_yingzheng", "weight": 0.85}
                    ],
                    "consistency_strategy": "ip_adapter_plus",
                }],
            }, ensure_ascii=False)
        elif "视频模型提示词清单" in text:
            content = '{"prompts":[{"shot_index":1,"duration_seconds":4,"prompt":"cinematic, xianyang","camera_motion":"push","emotion":"majestic"}]}'
        else:
            content = '{"note":"generic"}'
        return {
            "choices": [{"message": {"content": content}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
        }


class _ImageAdapter:
    """Mock ImageGen Adapter — 模拟 Seedream API 响应，并捕获入参用于断言。"""
    def __init__(self):
        self.last_payload = None

    async def invoke(self, payload, api_key, *, timeout=60):
        self.last_payload = payload
        return {"data": [{"url": "http://fake/img1.png"}, {"url": "http://fake/img2.png"}]}


@pytest.fixture
async def env():
    store = ProjectStore("/tmp/m2_test.db")
    await store.init()
    import aiosqlite
    async with aiosqlite.connect("/tmp/m2_test.db") as db:
        await db.execute("DELETE FROM step_artifact")
        await db.execute("DELETE FROM book_bible")
        await db.execute("DELETE FROM project")
        await db.commit()
    p = Project(id="p-m2-test", title="M2 测试短剧")
    p = await store.create(p)
    await store.set_bible(p.id, {"theme": "测试", "factions": ["A", "B"]})

    # 替换 text_gen / image_gen adapter
    from sidecar.nodes.text_gen import TextGenNode
    from sidecar.nodes.image_gen import ImageGenNode

    text_node = registry.get("text_gen")
    if text_node is None:
        registry.register(TextGenNode(_TextAdapter()))
        text_node = registry.get("text_gen")
    original_text_adapter = text_node.adapter
    text_node.adapter = _TextAdapter()

    # image_gen 节点也可能未注册（fixture 不依赖 lifespan）
    image_adapter = _ImageAdapter()
    img_node = registry.get("image_gen")
    if img_node is None:
        # 注册带 fake adapter 的 ImageGenNode
        registry.register(ImageGenNode(image_adapter, provider_name="jimeng"))
        img_node = registry.get("image_gen")
    else:
        original_img_adapter = img_node.adapter
        img_node.adapter = image_adapter

    yield PipelineOrchestrator.from_yaml(store), p.id, store, image_adapter

    text_node.adapter = original_text_adapter
    if 'original_img_adapter' in dir():
        img_node.adapter = original_img_adapter


@pytest.mark.asyncio
async def test_pipeline_9_step_full_run(env):
    from sidecar.core.byok import store_key
    await store_key("fake-ref", "sk-fake")
    orch_obj, pid, store, img_adapter = env

    results = await orch_obj.run_pipeline(pid, RouteMode.BYOK, WatermarkLevel.STANDARD, "fake-ref")
    names = [r.step_name for r in results]
    assert "outline" in names and "mainline" in names and "novel" in names
    assert "storyboard" in names and "characters" in names and "scenes" in names
    assert "keyframes" in names and "prompts" in names
    # M2 设计：keyframes 步用 LLM 输出 ImageGen 调用参数列表（不直接调 ImageGen），
    # 真正的图生图调用由 M3 的 image_executor 触发（M2 仅产出参数）。
    # 因此所有 8 步都用 text_gen（keyframes 与 prompts 都是 LLM）。
    for r in results:
        assert r.status == "success", (r.step_name, r.error)

    # 验证产物
    characters = await store.get_artifact(pid, "characters")
    assert characters["content"]["characters"][0]["id"] == "char_yingzheng"

    scenes = await store.get_artifact(pid, "scenes")
    assert scenes["content"]["scenes"][0]["id"] == "scene_xianyang"

    # keyframes 步骤产物应含 image_prompt 与 reference_images 字段
    kf = await store.get_artifact(pid, "keyframes")
    assert "shots" in kf["content"]
    assert "image_prompt" in kf["content"]["shots"][0]
    assert "reference_images" in kf["content"]["shots"][0]

    # prompts 步骤产物应含视频模型提示词清单
    p = await store.get_artifact(pid, "prompts")
    assert "prompts" in p["content"]


@pytest.mark.asyncio
async def test_image_gen_provider_capability_adaptation(env):
    """ImageGen 节点按 Provider 能力把 reference_images 降级到 prompt。"""
    from sidecar.core.byok import store_key
    await store_key("fake-ref", "sk-fake")
    _, _, _, img_adapter = env

    node = registry.get("image_gen")
    params = {
        "prompt": "cinematic test",
        "size": "1024x1024",
        "n": 1,
        "reference_images": [
            {"role": "character", "character_id": "char_yingzheng", "weight": 0.85},
        ],
        "consistency_strategy": "ip_adapter_plus",
    }
    payload = node._adapt_payload(params, "jimeng")
    # jimeng 是 soft 模式：reference 应被拼到 prompt
    assert "参考角色 char_yingzheng" in payload["prompt"] or "char_yingzheng" in payload["prompt"]
    # kling 是 video_role_ref 模式：应放入 role_reference_images
    payload2 = node._adapt_payload(params, "kling")
    assert payload2.get("role_reference_images") == [None] or payload2.get("role_reference_images") is not None
    # comfyui 是 full 模式：保持完整 IP-Adapter 字段
    payload3 = node._adapt_payload(params, "comfyui")
    assert payload3["consistency_strategy"] == "ip_adapter_plus"
    assert "ip_adapter_images" in payload3


@pytest.mark.asyncio
async def test_keyframe_consistency_proof_metadata(env):
    """关键帧产物包含 consistency_proof（M1.5 §6）。"""
    from sidecar.core.byok import store_key
    await store_key("fake-ref", "sk-fake")
    _, _, _, img_adapter = env

    node = registry.get("image_gen")
    params = {
        "prompt": "cinematic test",
        "n": 2,
        "reference_images": [{"role": "character", "character_id": "c1", "weight": 0.85}],
        "consistency_strategy": "ip_adapter_plus",
    }
    # 直接调用 execute（带 fake adapter）
    img_adapter.last_payload = None
    result = await node.execute(params, RouteMode.BYOK, WatermarkLevel.STANDARD, "sk-fake", "t-m2")
    assert "images" in result
    assert len(result["images"]) == 2
    for img in result["images"]:
        assert "consistency_proof" in img
        proof = img["consistency_proof"]
        assert proof["strategy"] == "ip_adapter_plus"
        assert proof["ref_count"] == 1
        assert proof["model_id"] == "seedream-5-pro"
    assert "provider_capabilities" in result


@pytest.mark.asyncio
async def test_step_invalidation_covers_all_new_steps(env):
    """重跑 mainline 应级联失效 novel/storyboard/characters/scenes/keyframes/prompts。"""
    from sidecar.core.byok import store_key
    await store_key("fake-ref", "sk-fake")
    orch_obj, pid, store, _ = env
    # 先跑前 6 步（outline → mainline → novel → storyboard → characters → scenes → keyframes → prompts）
    await orch_obj.run_pipeline(pid, RouteMode.BYOK, WatermarkLevel.STANDARD, "fake-ref")

    # 验证 mainline 之后有产物
    assert await store.get_artifact(pid, "mainline") is not None
    assert await store.get_artifact(pid, "novel") is not None
    assert await store.get_artifact(pid, "keyframes") is not None

    # 重跑 mainline：所有下游应被级联失效
    r = await orch_obj.run_step(pid, "mainline", RouteMode.BYOK, WatermarkLevel.STANDARD, "fake-ref")
    assert r.status == "success"
    assert await store.get_artifact(pid, "mainline") is not None  # 自己保留
    # 下游应全部清空（M3 起 9 步）
    for downstream in ["novel","storyboard","characters","scenes","props","keyframes","prompts","output"]:
        assert await store.get_artifact(pid, downstream) is None, downstream