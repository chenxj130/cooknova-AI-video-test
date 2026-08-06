"""合规中心服务：令牌签发、开关下发、审计聚合。"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import jwt
from .config import settings


def issue_compliance_token(user_id: str, node_id: str, ttl_minutes: int | None = None) -> str:
    """
    🔴 能力的合规令牌签名（安全审计 C-6 后已加固）。
    - 使用独立密钥（compliance_token_secret），与用户 JWT 分离
    - 绑定 sub（user_id）/ node_id / scope（compliance）/ iat / exp
    - 生产环境必须显式设置 AI_SERVER_COMPLIANCE_TOKEN_SECRET；占位符拒绝签发
    """
    secret = settings.compliance_token_secret
    if not secret or secret == "__PLACEHOLDER__":
        raise RuntimeError(
            "[compliance] AI_SERVER_COMPLIANCE_TOKEN_SECRET 未配置；"
            "请生成 ≥ 32-byte 随机串并通过环境变量注入。"
        )
    ttl = ttl_minutes if ttl_minutes is not None else settings.compliance_token_ttl_minutes
    now = int(datetime.now(timezone.utc).timestamp())
    payload = {
        "iss": "ai-server",
        "sub": user_id,
        "node_id": node_id,
        "scope": "compliance",
        "iat": now,
        "exp": now + ttl * 60,
    }
    return jwt.encode(payload, secret, algorithm=settings.jwt_alg)


def verify_compliance_token(token: str, expected_node_id: str) -> dict:
    """
    校验合规令牌——签名 + iss + node_id + exp。
    供服务端内部或 Sidecar 验签使用（共用密钥）。
    """
    secret = settings.compliance_token_secret
    if not secret:
        raise PermissionError("compliance token secret 未配置（服务端不可校验）")
    payload = jwt.decode(token, secret, algorithms=[settings.jwt_alg])
    if payload.get("iss") != "ai-server":
        raise PermissionError("合规令牌 issuer 非法")
    if payload.get("scope") != "compliance":
        raise PermissionError("合规令牌 scope 非法")
    if payload.get("node_id") != expected_node_id:
        raise PermissionError(f"合规令牌与节点 {expected_node_id} 不匹配（实际 {payload.get('node_id')}）")
    return payload