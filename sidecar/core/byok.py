"""
BYOK Key 存储（客户端 / Sidecar 视角）。
M0 策略：Sidecar 不持久化用户原值 Key；客户端把 Key 写入 OS 钥匙串，
提交任务时通过 byok_key_ref 引用，Sidecar 通过同一进程内的内存密钥表解析。
真实场景下 Sidecar 是 Electron 子进程 IPC 桥；为可独立测试，Sidecar 提供 mock 接口。
M5.5（K04）：增加多平台发布 Key 管理。
"""
from __future__ import annotations

import asyncio
import logging
import uuid

log = logging.getLogger("byok")

# 进程内 mock 解析（生产由 Electron 主进程通过 IPC 注入 Key）
_VAULT: dict[str, str] = {}
_LOCK = asyncio.Lock()


# ============================================================
# M0：通用 BYOK Key
# ============================================================
async def store_key(ref: str, api_key: str) -> None:
    async with _LOCK:
        _VAULT[ref] = api_key


async def resolve_byok_key(ref: str | None) -> str:
    """若 ref 为空返回占位空串（BYOK 必传 ref，否则应被上层拒绝）。"""
    if not ref:
        raise PermissionError("BYOK 通道必须提供 byok_key_ref")
    async with _LOCK:
        key = _VAULT.get(ref)
    if not key:
        raise PermissionError(f"未找到 BYOK 引用 {ref}（可能进程重启，请重新提交）")
    return key


async def list_refs() -> list[str]:
    return list(_VAULT.keys())


# ============================================================
# K04：多平台发布 Key 管理（抖音/快手/视频号）
# ============================================================
SUPPORTED_PUBLISH_PROVIDERS = ("douyin", "kuaishou", "wechat")


async def store_publish_key(provider: str, api_key: str) -> str:
    """录入多平台发布用 Key，返回 ref。"""
    if provider not in SUPPORTED_PUBLISH_PROVIDERS:
        raise PermissionError(f"unsupported publish provider: {provider}")
    async with _LOCK:
        ref = f"publish:{provider}:{uuid.uuid4().hex[:8]}"
        _VAULT[ref] = api_key
    return ref


async def resolve_publish_key(provider: str, ref: str | None) -> str:
    """解析 publish Key；BYOK 模式下传 ref，否则需走云端代付（暂未实现）。"""
    if not ref:
        raise PermissionError(
            "发布需要提供 publish Key；请到设置中录入，或使用云端代付通道（M5.5+ 上线）"
        )
    async with _LOCK:
        key = _VAULT.get(ref)
    if not key:
        raise PermissionError(f"publish Key 引用 {ref} 不存在")
    return key