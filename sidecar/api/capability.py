"""
能力节点路由：列表 / 详情 / 成本预估。
供前端导航与表单动态渲染。
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ai_platform_protocol import NodeInfo
from ..core.capability import registry

router = APIRouter(prefix="/api/capabilities", tags=["capabilities"])


@router.get("", response_model=list[NodeInfo])
async def list_capabilities() -> list[NodeInfo]:
    return registry.list()


@router.get("/{node_id}", response_model=NodeInfo)
async def get_capability(node_id: str) -> NodeInfo:
    info = next((n for n in registry.list() if n.node_id == node_id), None)
    if not info:
        raise HTTPException(404, f"node not found: {node_id}")
    return info


@router.post("/{node_id}/estimate")
async def estimate(node_id: str, params: dict) -> dict:
    node = registry.get(node_id)
    if not node:
        raise HTTPException(404, f"node not found: {node_id}")
    cost = await node.estimate_cost(params)
    return {
        "provider": cost.provider, "model": cost.model,
        "unit": cost.unit, "unit_price": cost.unit_price,
        "estimated": cost.estimated, "currency": cost.currency,
    }