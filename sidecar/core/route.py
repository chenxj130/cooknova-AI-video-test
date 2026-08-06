"""算力路由决策。简单策略：用户显式选 BYOK/RELAY > 在线检查 > 默认。
M0 仅实现第一档。"""
from __future__ import annotations

from ai_platform_protocol import RouteMode


def decide_route(user_choice: RouteMode | None, node_supports: dict[str, bool]) -> RouteMode:
    if user_choice is not None:
        if user_choice == RouteMode.BYOK and not node_supports.get("byok", True):
            raise PermissionError("该能力不支持 BYOK 通道")
        if user_choice == RouteMode.RELAY and not node_supports.get("relay", True):
            raise PermissionError("该能力不支持 RELAY 通道")
        return user_choice
    return RouteMode.BYOK