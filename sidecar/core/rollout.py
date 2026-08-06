"""
灰度发布控制（V0.3 R5）：按 user_id 分桶 / 远程开关 / 强制升级。
M5 实现：
  - rollout_buckets：控制桶 / 实验桶 / 全量桶（按 user_id 哈希分配）
  - 远程配置：服务端可下发 user_id → bucket 映射覆盖
  - 强制升级：客户端版本不在范围内时提示升级
M5.5（K07）：启动拉取 + 心跳增量同步远程配置
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
from dataclasses import dataclass, field
from typing import Optional

try:
    import httpx
except ImportError:
    httpx = None  # type: ignore

log = logging.getLogger("rollout")


@dataclass
class RolloutPolicy:
    """灰度策略：把用户按 hash 分桶。"""
    buckets: dict[str, float] = field(default_factory=lambda: {
        "control": 0.5,     # 50% 控制组（不含新功能）
        "experimental": 0.3, # 30% 实验组（含新功能）
        "full": 0.2,        # 20% 全量组
    })
    overrides: dict[str, str] = field(default_factory=dict)  # K07：远程 user_id → bucket 覆盖
    min_version: str = "0.3.0"  # 强制最低版本

    def bucket_for(self, user_id: int | str) -> str:
        """按 user_id 哈希分桶，结果稳定。"""
        # K07：远程覆盖优先
        key = str(user_id)
        if key in self.overrides:
            return self.overrides[key]
        h = hashlib.sha256(key.encode()).hexdigest()
        # 取前 8 位 hex → 整数 → [0, 1)
        v = int(h[:8], 16) / 0xFFFFFFFF
        cum = 0.0
        for name, ratio in sorted(self.buckets.items()):
            cum += ratio
            if v <= cum:
                return name
        return "full"

    def is_feature_enabled(self, user_id: int | str, feature: str) -> bool:
        """新功能启用判断：仅 experimental / full 桶可见。"""
        bucket = self.bucket_for(user_id)
        # 简化：每个 feature 默认所有桶可见；特殊 feature 仅 experimental+
        restricted = {"face_swap", "try_on", "publish_multiplatform"}
        if feature in restricted:
            return bucket in ("experimental", "full")
        return True


default_rollout = RolloutPolicy()


def check_min_version(client_version: str, min_version: str | None = None) -> bool:
    """强制升级检查。"""
    mv = min_version or default_rollout.min_version
    try:
        from packaging.version import Version
        return Version(client_version) >= Version(mv)
    except Exception:
        return True


# ============================================================
# K07：远程灰度配置拉取
# ============================================================
async def fetch_remote_rollout(server_url: str, sidecar_token: str) -> Optional[RolloutPolicy]:
    """从云后端拉取远程灰度配置。"""
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            r = await client.get(
                f"{server_url}/api/compliance/rollout/config",
                headers={"X-Sidecar-Token": sidecar_token},
            )
            r.raise_for_status()
            cfg = r.json()
        policy = RolloutPolicy(
            buckets=cfg.get("defaults", {"control": 0.5, "experimental": 0.3, "full": 0.2}),
            overrides=cfg.get("overrides", {}),
            min_version=cfg.get("min_version", "0.3.0"),
        )
        log.info("remote rollout loaded: %d overrides", len(policy.overrides))
        return policy
    except Exception as e:
        log.warning("remote rollout load failed (using local default): %s", e)
        return None


async def apply_remote_rollout(server_url: str, sidecar_token: str) -> None:
    """覆盖默认 policy。"""
    global default_rollout
    remote = await fetch_remote_rollout(server_url, sidecar_token)
    if remote is not None:
        default_rollout = remote