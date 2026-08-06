"""
跨端共享协议 - 单一真源（Single Source of Truth）。
所有枚举/常量/数据类定义在此；Sidecar / Server / 客户端均从此处导入或镜像生成 TS。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


class ComplianceLevel(str, Enum):
    GREEN = "green"   # 无权属争议：仅审计
    YELLOW = "yellow" # 可能被滥用：用途声明+审计
    RED = "red"       # 肖像权/人脸：强制令牌+永久显式水印


class RouteMode(str, Enum):
    BYOK = "byok"     # 用户自带 Key 直连 Provider
    RELAY = "relay"   # 官方代付通道


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELED = "canceled"


class WatermarkLevel(str, Enum):
    """第九条豁免通道下的三档显式标识档位（🔴 能力永远 STANDARD）"""
    STANDARD = "standard"  # 免费档：标准显式标识
    LIGHT = "light"        # 付费档·轻：弱化但仍可感知
    CLEAN = "clean"        # 付费档·净：无显式标识（仅 🔴 能力禁用 + 隐式标识永留）


@dataclass
class NodeInfo:
    """能力节点元信息（启动时注册）"""
    node_id: str                # 如 "text_gen"
    title: str                  # 用户可见名
    compliance: ComplianceLevel
    supports_byok: bool = True
    supports_relay: bool = True
    requires_token: bool = False  # 红色节点 True
    description: str = ""


@dataclass
class SubmitParams:
    """任务提交参数"""
    node_id: str
    params: dict[str, Any]
    route_mode: RouteMode
    watermark_level: WatermarkLevel = WatermarkLevel.STANDARD
    # BYOK 模式下用户在客户端已加密存的 Key 引用（Sidecar 不持久化原值）
    byok_key_ref: Optional[str] = None
    # 🔴 能力需令牌（云端签发）
    compliance_token: Optional[str] = None
    # 优先级与超时（可选）
    priority: int = 5
    timeout_seconds: int = 600


@dataclass
class Task:
    """任务对象（Sidecar 内存 + 落盘 SQLite 双写）"""
    id: str
    node_id: str
    params: dict[str, Any]
    route_mode: RouteMode
    watermark_level: WatermarkLevel
    status: TaskStatus = TaskStatus.PENDING
    progress: int = 0          # 0-100
    result: Optional[dict[str, Any]] = None
    error: Optional[str] = None
    compliance_token: Optional[str] = None
    created_at: str = ""
    updated_at: str = ""


@dataclass
class FeatureFlag:
    """远程开关（云端下发，Sidecar 启动+心跳同步）"""
    node_id: str
    enabled: bool
    reason: str = ""
    version_constraint: str = ""   # 客户端版本约束，如 ">=0.3.0"
    region_constraint: list[str] = field(default_factory=list)


@dataclass
class AuditRecord:
    """审计记录（合规骨架核心产物，Sidecar 写本地+上报云端）"""
    task_id: str
    node_id: str
    compliance_level: ComplianceLevel
    route_mode: RouteMode
    watermark_level: WatermarkLevel
    asset_hashes: list[str] = field(default_factory=list)  # 输入素材 SHA-256
    auth_record_id: Optional[str] = None  # 🔴 能力的授权记录 ID
    operator: str = ""                    # 用户/设备标识
    occurred_at: str = ""