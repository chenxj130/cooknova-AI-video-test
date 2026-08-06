"""
短剧编排器（M1）。
设计原则（V0.2 §2.3）：
  - Pipeline 以 YAML 声明步骤 × 绑定能力节点 × 提示词模板 × 产出 Schema × 并行性
  - 步骤产物结构化入库，支持"重生成当前段"=单步重跑 + 下游级联失效
  - "全书设定"作为全局上下文注入每步 LLM 调用
  - M1 实现 4 步：outline → mainline → novel → storyboard
  - 同步执行：直接调用节点 execute()，不走 task_queue（M2 接图/视频时再异步化）
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Optional

import yaml

from ai_platform_protocol import RouteMode, WatermarkLevel
from .capability import registry
from .compliance import WatermarkPipeline, audit_log
from .byok import resolve_byok_key
from .config import settings
from .project_store import ProjectStore

log = logging.getLogger("orchestrator")


@dataclass
class StepSpec:
    name: str
    title: str
    node_id: str
    prompt_template: str
    output_schema: dict
    parallel_episodes: bool = False
    depends_on: list[str] = field(default_factory=list)


PIPELINE_YAML = """
steps:
  - name: outline
    title: 大纲
    node_id: text_gen
    prompt_template: |
      你是一位资深短剧编剧。请基于以下"全书设定"，为项目《{{title}}》（目标 {{target_episodes}} 集）撰写整体大纲。
      要求结构化输出 JSON，字段：theme（核心主题）、hook（钩子）、arc（三幕结构概述）、episode_count（int）、character_archetypes（角色原型列表）。
      全书设定：
      {{bible}}
    output_schema:
      theme: string
      hook: string
      arc: string
      episode_count: int
      character_archetypes: array

  - name: mainline
    title: 主线
    node_id: text_gen
    depends_on: [outline]
    prompt_template: |
      你是一位世界观架构师。基于大纲与全书设定，撰写本项目的"主线 / 故事圣经"。
      必须输出 JSON 字段：narrative_promise（核心叙事承诺）、tone（基调）、audience（受众画像）、
      world_rules（世界规则对象）、power_system（力量体系对象）、factions（阵营势力数组）。
      全书设定：{{bible}}
      大纲：{{outline}}
    output_schema:
      narrative_promise: string
      tone: string
      audience: string
      world_rules: object
      power_system: object
      factions: array

  - name: novel
    title: 小说/正文
    node_id: text_gen
    depends_on: [mainline]
    parallel_episodes: false
    prompt_template: |
      基于主线与全书设定，撰写第 {{episode_index}} 集（全集 {{target_episodes}}）。
      全书设定：{{bible}}
      主线：{{mainline}}
      大纲：{{outline}}
      要求：1500-2500 字，类型化叙事，强情绪节拍。
      输出 JSON 字段：title（集标题）、synopsis（一句话概要）、body（正文）、climax_beat（高潮节拍）。
    output_schema:
      title: string
      synopsis: string
      body: string
      climax_beat: string

  - name: storyboard
    title: 分镜
    node_id: text_gen
    depends_on: [novel]
    prompt_template: |
      基于第 {{episode_index}} 集小说正文，拆解为镜头列表（6-12 个）。
      每个镜头输出：index、shot_type（远/中/近/特）、camera_movement、description、dialogue、emotion、characters（出场角色名列表）。
      正文：{{novel}}
      主线（情绪参考）：{{mainline}}
      输出为 JSON，结构为 {"shots" 列表包含上述字段的对象}。
    output_schema:
      shots: array

  - name: characters
    title: 角色设定
    node_id: text_gen
    depends_on: [mainline]
    prompt_template: |
      基于主线与全书设定，提取主要角色清单（建议 8-15 个），每个角色输出：
      id（如 char_yingzheng）、name、role（protagonist/antagonist/supporting）、appearance（中文外貌描述）、
      costume（服饰描述）、personality（性格关键词）、signature_item（标志性道具）。
      主线：{{mainline}}
      全书设定：{{bible}}
      大纲：{{outline}}
      输出 JSON 字段 characters（数组）。
    output_schema:
      characters: array

  - name: scenes
    title: 场景设定
    node_id: text_gen
    depends_on: [mainline]
    prompt_template: |
      基于主线与全书设定，提取主要场景清单（建议 6-12 个），每个场景输出：
      id、name、location（地理位置描述）、time_period（时代/时段）、atmosphere（氛围关键词）、
      key_features（标志性视觉特征数组）、color_tone（色调描述）。
      主线：{{mainline}}
      全书设定：{{bible}}
      输出 JSON 字段 scenes（数组）。
    output_schema:
      scenes: array

  - name: props
    title: 道具设定
    node_id: text_gen
    depends_on: [mainline]
    prompt_template: |
      基于主线与全书设定，提取主要道具清单（建议 5-12 个），每个道具输出：
      id、name、category（武器/工具/服饰/法器/文档）、owner_character（归属角色 id）、description、visual_feature。
      主线：{{mainline}}
      全书设定：{{bible}}
      输出 JSON 字段 props（数组）。
    output_schema:
      props: array

  - name: keyframes
    title: 关键帧
    node_id: text_gen
    depends_on: [storyboard, characters, scenes]
    prompt_template: |
      基于分镜与角色设定，生成关键帧的 ImageGen 调用参数列表（每个镜头一张）。
      对每个分镜镜头，输出 image_prompt（英文电影级提示词）、negative_prompt、reference_images 列表、
      consistency_strategy（ip_adapter_plus / lora_mix / reference_only）。
      每个 reference_image 形如 角色属性=character 标识=char_xxx 权重=0.85 的对象。
      分镜：{{storyboard}}
      角色：{{characters}}
      场景：{{scenes}}
      输出 JSON 字段 shots（数组，每项含 image_prompt / negative_prompt / reference_images / consistency_strategy）。
    output_schema:
      shots: array

  - name: prompts
    title: 提示词汇总
    node_id: text_gen
    depends_on: [keyframes]
    prompt_template: |
      基于关键帧，聚合为按分镜顺序排列的视频模型提示词清单（含镜头时长、动作、镜头语言）。
      关键帧：{{keyframes}}
      输出 JSON 字段 prompts（数组，每项含 shot_index、duration_seconds、prompt、camera_motion、emotion）。
    output_schema:
      prompts: array

  - name: output
    title: 输出汇总
    node_id: text_gen
    depends_on: [keyframes, prompts]
    prompt_template: |
      汇总本集所有产物到一份"成片清单"，便于后续导出与对账。
      全书设定：{{bible}}
      大纲：{{outline}}
      主线：{{mainline}}
      小说：{{novel}}
      分镜：{{storyboard}}
      角色：{{characters}}
      场景：{{scenes}}
      关键帧：{{keyframes}}
      提示词：{{prompts}}
      输出 JSON 字段 summary（含 shot_count、total_duration_estimate、characters_count、scenes_count）。
    output_schema:
      summary: object
"""


@dataclass
class StepRunResult:
    step_name: str
    status: str
    artifact_id: str
    content: dict
    task_id: str = ""
    error: Optional[str] = None


class PipelineOrchestrator:
    def __init__(self, store: ProjectStore, pipeline: list[StepSpec]):
        self.store = store
        self.steps = {s.name: s for s in pipeline}

    @classmethod
    def from_yaml(cls, store: ProjectStore, yaml_text: str = PIPELINE_YAML) -> "PipelineOrchestrator":
        data = yaml.safe_load(yaml_text)
        steps = [StepSpec(**s) for s in data["steps"]]
        # K01（M5.5）：注册 DAG 到 ProjectStore
        from .project_store import set_project_dag
        set_project_dag([{"name": s.name, "depends_on": list(s.depends_on)} for s in steps])
        return cls(store, steps)

    @staticmethod
    def render(tmpl: str, ctx: dict) -> str:
        class SafeDict(dict):
            def __missing__(self, k):
                return ""
        return tmpl.format_map(SafeDict(**ctx))

    @staticmethod
    def _safe_parse_json(text: str) -> Optional[dict]:
        text = text.strip()
        m = re.search(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", text, re.S)
        if m:
            text = m.group(1)
        for opener, closer in [("{", "}"), ("[", "]")]:
            start = text.find(opener)
            if start == -1:
                continue
            depth = 0
            for i in range(start, len(text)):
                if text[i] == opener:
                    depth += 1
                elif text[i] == closer:
                    depth -= 1
                    if depth == 0:
                        cand = text[start:i + 1]
                        try:
                            obj = json.loads(cand)
                            return obj if isinstance(obj, dict) else {"items": obj}
                        except Exception:
                            break
        return None

    async def _ctx(self, project_id: str, step: StepSpec, episode_index: int) -> dict:
        proj = await self.store.get(project_id)
        if not proj:
            raise ValueError(f"project not found: {project_id}")
        bible = await self.store.get_bible(project_id)
        ctx: dict[str, Any] = {
            "title": proj.title,
            "target_episodes": proj.target_episodes,
            "bible": json.dumps(bible.content, ensure_ascii=False) if bible.content else "(暂无全局设定)",
        }
        for dep in step.depends_on:
            a = await self.store.get_artifact(project_id, dep, episode_index)
            ctx[dep] = json.dumps(a["content"], ensure_ascii=False) if a else "(尚未生成)"
        ctx["episode_index"] = episode_index + 1
        return ctx

    async def _execute_node(self, step: StepSpec, prompt: str,
                            route_mode: RouteMode, watermark: WatermarkLevel,
                            byok_key_ref: Optional[str], task_id: str) -> dict:
        """同步执行：直接调用节点 execute()。水印与审计复用以保证合规一致性。"""
        node = registry.get(step.node_id)
        if not node:
            raise ValueError(f"node not found: {step.node_id}")

        # 远程开关闸门
        from .compliance import feature_flags
        enabled, reason = feature_flags.is_enabled(step.node_id)
        if not enabled:
            raise PermissionError(f"能力 {step.node_id} 已被远程禁用: {reason}")

        # 水印档位守卫
        WatermarkPipeline.guard(watermark, node.info.compliance)

        # 解析 API Key
        if route_mode == RouteMode.BYOK:
            api_key = await resolve_byok_key(byok_key_ref)
        else:
            api_key = settings.relay_auth_token

        # 执行节点
        params = {"messages": [{"role": "user", "content": prompt}], "max_tokens": 2048}
        raw = await node.execute(params, route_mode, watermark, api_key, task_id)

        # 应用水印 + 隐式标识（与 task_queue execute_envelope 路径保持一致）
        if step.node_id in {"text_gen"} and isinstance(raw, dict):
            text = raw.get("text", "")
            raw["text"] = WatermarkPipeline.apply_text(text, watermark, step.node_id)
        if isinstance(raw, dict):
            raw["implicit_metadata"] = WatermarkPipeline.build_implicit_metadata(
                task_id=task_id, node_id=step.node_id, level=watermark,
                route_mode=route_mode, compliance=node.info.compliance,
            )
        return raw

    async def run_step(self, project_id: str, step_name: str,
                       route_mode: RouteMode = RouteMode.BYOK,
                       watermark_level: WatermarkLevel = WatermarkLevel.STANDARD,
                       byok_key_ref: Optional[str] = None,
                       episode_index: int = 0,
                       on_progress: Optional[Callable[[str, int], Awaitable[None]]] = None) -> StepRunResult:
        step = self.steps.get(step_name)
        if not step:
            raise ValueError(f"unknown step: {step_name}")

        if on_progress: await on_progress(step_name, 10)

        ctx = await self._ctx(project_id, step, episode_index)
        prompt = self.render(step.prompt_template, ctx)

        if on_progress: await on_progress(step_name, 30)

        import uuid as _uuid
        task_id = f"pipe-{_uuid.uuid4().hex[:12]}"

        try:
            raw = await self._execute_node(step, prompt, route_mode, watermark_level, byok_key_ref, task_id)
        except Exception as e:
            log.exception("step failed: %s", step_name)
            return StepRunResult(step_name=step_name, status="failed",
                                 artifact_id="", content={}, error=str(e))

        if on_progress: await on_progress(step_name, 80)

        text = raw.get("text", "") if isinstance(raw, dict) else ""
        parsed = self._safe_parse_json(text) or {"raw_text": text}

        # 级联失效 + 入库
        await self.store.invalidate_after(project_id, step_name, episode_index)
        artifact = await self.store.upsert_artifact(
            project_id=project_id, step_name=step_name, episode_index=episode_index,
            status="success", content=parsed, task_id=task_id, model_id=step.node_id,
        )

        if on_progress: await on_progress(step_name, 100)
        return StepRunResult(step_name=step_name, status="success",
                             artifact_id=artifact["id"], content=parsed, task_id=task_id)

    async def run_pipeline(self, project_id: str,
                           route_mode: RouteMode = RouteMode.BYOK,
                           watermark_level: WatermarkLevel = WatermarkLevel.STANDARD,
                           byok_key_ref: Optional[str] = None,
                           episode_index: int = 0,
                           on_step: Optional[Callable[[str, str], Awaitable[None]]] = None
                           ) -> list[StepRunResult]:
        results: list[StepRunResult] = []
        for s in self.steps.values():
            if on_step:
                await on_step(s.name, "running")
            r = await self.run_step(project_id, s.name, route_mode, watermark_level,
                                    byok_key_ref, episode_index)
            results.append(r)
            if on_step:
                await on_step(s.name, r.status)
            if r.status != "success":
                break
        return results


def get_orchestrator() -> PipelineOrchestrator:
    return PipelineOrchestrator.from_yaml(ProjectStore(settings.sqlite_path))