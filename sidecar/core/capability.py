"""
能力节点框架（V0.2 §2.2 统一接口）：
  - CapabilityNode 基类
  - Provider Adapter 模式
  - 节点注册中心
Sidecar 启动时扫描 nodes/ 目录，注册所有节点。
"""
from __future__ import annotations

import abc
import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Optional

from ai_platform_protocol import (
    ComplianceLevel,
    NodeInfo,
    RouteMode,
    WatermarkLevel,
)
from .compliance import audit_log, feature_flags, watermark_pipeline
from .task_queue import TaskEnvelope, task_queue

log = logging.getLogger("capability")


@dataclass
class CostEstimate:
    """成本预估（接入计费与前端预显）"""
    provider: str
    model: str
    unit_price: float
    unit: str         # "1k_tokens" / "image" / "second"
    estimated: float  # 预估用量
    currency: str = "CNY"


class ProviderAdapter(abc.ABC):
    """云端 Provider Adapter 基类。M0 仅实现 BYOK 通道直连 HTTP。"""

    def __init__(self, name: str, api_base: str, default_key: Optional[str] = None):
        self.name = name
        self.api_base = api_base
        self._default_key = default_key

    @abc.abstractmethod
    async def invoke(self, payload: dict, api_key: str, *, timeout: int = 60) -> dict: ...


class CapabilityNode(abc.ABC):
    """能力节点基类。"""

    info: NodeInfo = None  # type: ignore

    @abc.abstractmethod
    async def execute(self, params: dict, route_mode: RouteMode, watermark: WatermarkLevel,
                      api_key: str, task_id: str) -> dict: ...

    @abc.abstractmethod
    async def estimate_cost(self, params: dict) -> CostEstimate: ...


# ============================================================
# 注册中心
# ============================================================
class NodeRegistry:
    def __init__(self) -> None:
        self._nodes: dict[str, CapabilityNode] = {}

    def register(self, node: CapabilityNode) -> None:
        assert node.info is not None, "node.info 必须设置"
        self._nodes[node.info.node_id] = node
        log.info("registered node: %s (%s)", node.info.node_id, node.info.compliance.value)

    def list(self) -> list[NodeInfo]:
        return [n.info for n in self._nodes.values()]

    def get(self, node_id: str) -> Optional[CapabilityNode]:
        return self._nodes.get(node_id)


registry = NodeRegistry()


# ============================================================
# 任务执行入口（被 task_queue 调用）
# ============================================================
async def execute_envelope(env: TaskEnvelope, api_key: str) -> dict:
    """
    由 TaskQueue 调度：
      1. 远程开关闸门
      2. 🔴 令牌校验
      3. 水印档位守卫
      4. 执行节点
      5. 应用水印（文本/图像）
      6. 写审计
    """
    node = registry.get(env.node_id)
    if node is None:
        raise ValueError(f"未知能力节点: {env.node_id}")

    # 1) 远程开关
    enabled, reason = feature_flags.is_enabled(env.node_id)
    if not enabled:
        raise PermissionError(f"能力 {env.node_id} 已被云端禁用: {reason}")

    # 2) 🔴 令牌
    from .compliance import ComplianceTokenGuard
    ComplianceTokenGuard.verify(env.compliance_token, env.node_id, node.info.compliance)

    # 3) 水印档位守卫
    watermark_pipeline.guard(env.watermark_level, node.info.compliance)

    # 4) 执行
    raw = await node.execute(env.params, env.route_mode, env.watermark_level, api_key, env.task_id)

    # 5) 应用水印（文本类即时；图像类在节点内调 WatermarkPipeline）
    if node.info.node_id in {"text_gen"}:
        out_text = raw.get("text", "")
        raw["text"] = watermark_pipeline.apply_text(out_text, env.watermark_level, env.node_id)

    # 隐式标识（所有节点）
    raw["implicit_metadata"] = watermark_pipeline.build_implicit_metadata(
        task_id=env.task_id, node_id=env.node_id, level=env.watermark_level,
        route_mode=env.route_mode, compliance=node.info.compliance,
        extra=raw.get("extra_metadata"),
    )

    # 6) 审计
    import datetime
    rec = AuditRecordShim(
        task_id=env.task_id, node_id=env.node_id,
        compliance_level=node.info.compliance, route_mode=env.route_mode,
        watermark_level=env.watermark_level, asset_hashes=raw.get("asset_hashes", []),
        auth_record_id=env.compliance_token, operator=env.operator,
        occurred_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
    )
    await audit_log.write(rec)

    return raw


# 延迟导入避免循环
from ai_platform_protocol import AuditRecord as AuditRecordShim  # noqa: E402