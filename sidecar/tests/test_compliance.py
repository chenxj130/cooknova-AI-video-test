"""合规骨架单元测试。"""
import asyncio
import time

import jwt as pyjwt
import pytest
from ai_platform_protocol import (
    AuditRecord, ComplianceLevel, RouteMode, WatermarkLevel,
)
from sidecar.core.compliance import (
    WatermarkPipeline, ComplianceTokenGuard,
)
from sidecar.core.config import settings


_TEST_SECRET = "unit-test-compliance-secret"


@pytest.fixture(autouse=True)
def _ensure_token_secret(monkeypatch):
    """每个测试都注入合规令牌密钥；Sidecar 不挂 SSOT，缺则 fail-closed。"""
    monkeypatch.setattr(settings, "compliance_token_secret", _TEST_SECRET, raising=False)
    yield


def test_text_watermark_levels():
    assert "【AI生成·本平台出品】" in WatermarkPipeline.apply_text("x", WatermarkLevel.STANDARD, "t")
    assert "·AI生成·" in WatermarkPipeline.apply_text("x", WatermarkLevel.LIGHT, "t")
    assert WatermarkPipeline.apply_text("x", WatermarkLevel.CLEAN, "t") == "x"


def test_red_guard_blocks_clean():
    with pytest.raises(PermissionError):
        WatermarkPipeline.guard(WatermarkLevel.CLEAN, ComplianceLevel.RED)


def test_red_token_required():
    with pytest.raises(PermissionError, match="需签署协议"):
        ComplianceTokenGuard.verify(None, "face_swap", ComplianceLevel.RED)


def test_token_format_malformed_rejected():
    """任意非 JWT 三段格式立即拒绝。"""
    with pytest.raises(PermissionError, match="格式非法|签名|issuer"):
        ComplianceTokenGuard.verify("not-a-jwt", "face_swap", ComplianceLevel.RED)
    with pytest.raises(PermissionError):
        ComplianceTokenGuard.verify("a.b.c", "face_swap", ComplianceLevel.RED)


def test_token_fails_when_secret_missing(monkeypatch):
    """密钥未配置时 fail-closed——拒绝所有 🔴 能力调用。"""
    monkeypatch.setattr(settings, "compliance_token_secret", "", raising=False)
    valid = pyjwt.encode(
        {"iss": "ai-server", "sub": "u1", "node_id": "face_swap", "scope": "compliance",
         "iat": int(time.time()), "exp": int(time.time()) + 60},
        "dummy", algorithm="HS256",
    )
    with pytest.raises(PermissionError, match="密钥未配置"):
        ComplianceTokenGuard.verify(valid, "face_swap", ComplianceLevel.RED)


def test_token_wrong_signature_rejected():
    """用错密钥签发的 token 必须被拒绝。"""
    forged = pyjwt.encode(
        {"iss": "ai-server", "sub": "u1", "node_id": "face_swap", "scope": "compliance",
         "iat": int(time.time()), "exp": int(time.time()) + 60},
        "wrong-secret-not-the-sidecar-one", algorithm="HS256",
    )
    with pytest.raises(PermissionError, match="签名|issuer"):
        ComplianceTokenGuard.verify(forged, "face_swap", ComplianceLevel.RED)


def test_token_expired_rejected():
    """过期 token 必须被拒绝。"""
    expired = pyjwt.encode(
        {"iss": "ai-server", "sub": "u1", "node_id": "face_swap", "scope": "compliance",
         "iat": int(time.time()) - 7200, "exp": int(time.time()) - 60},
        _TEST_SECRET, algorithm="HS256",
    )
    with pytest.raises(PermissionError, match="过期"):
        ComplianceTokenGuard.verify(expired, "face_swap", ComplianceLevel.RED)


def test_token_wrong_node_rejected():
    """节点不匹配的 token 必须被拒绝（防止拿 face_swap 的 token 跑 try_on）。"""
    wrong_node = pyjwt.encode(
        {"iss": "ai-server", "sub": "u1", "node_id": "try_on", "scope": "compliance",
         "iat": int(time.time()), "exp": int(time.time()) + 60},
        _TEST_SECRET, algorithm="HS256",
    )
    with pytest.raises(PermissionError, match="节点|不匹配"):
        ComplianceTokenGuard.verify(wrong_node, "face_swap", ComplianceLevel.RED)


def test_token_wrong_issuer_rejected():
    """issuer 非 ai-server（可能是伪造方签发）必须被拒绝。"""
    wrong_iss = pyjwt.encode(
        {"iss": "evil-server", "sub": "u1", "node_id": "face_swap", "scope": "compliance",
         "iat": int(time.time()), "exp": int(time.time()) + 60},
        _TEST_SECRET, algorithm="HS256",
    )
    with pytest.raises(PermissionError, match="issuer"):
        ComplianceTokenGuard.verify(wrong_iss, "face_swap", ComplianceLevel.RED)


def test_token_wrong_scope_rejected():
    """scope 非 compliance 必须被拒绝（防止用 user-jwt 蒙混）。"""
    wrong_scope = pyjwt.encode(
        {"iss": "ai-server", "sub": "u1", "node_id": "face_swap", "scope": "user",
         "iat": int(time.time()), "exp": int(time.time()) + 60},
        _TEST_SECRET, algorithm="HS256",
    )
    with pytest.raises(PermissionError, match="scope"):
        ComplianceTokenGuard.verify(wrong_scope, "face_swap", ComplianceLevel.RED)


def test_token_valid_accepted():
    """合规 token 完整路径——签发 → 验签通过（无异常）。"""
    valid = pyjwt.encode(
        {"iss": "ai-server", "sub": "u1", "node_id": "face_swap", "scope": "compliance",
         "iat": int(time.time()), "exp": int(time.time()) + 60},
        _TEST_SECRET, algorithm="HS256",
    )
    # 无异常 = 通过
    ComplianceTokenGuard.verify(valid, "face_swap", ComplianceLevel.RED)


def test_yellow_node_no_token_required():
    """🟡 能力不强制 token——CLEAN/LIGHT 仍允许。"""
    ComplianceTokenGuard.verify(None, "image_gen", ComplianceLevel.YELLOW)
    ComplianceTokenGuard.verify(None, "text_gen", ComplianceLevel.YELLOW)


def test_implicit_metadata_is_complete():
    md = WatermarkPipeline.build_implicit_metadata(
        task_id="t1", node_id="text_gen",
        level=WatermarkLevel.LIGHT, route_mode=RouteMode.BYOK,
        compliance=ComplianceLevel.YELLOW,
    )
    for k in ("ai_generated", "task_id", "node_id", "watermark_level",
              "route_mode", "compliance", "issued_at"):
        assert k in md
    assert md["ai_generated"] is True
    assert md["compliance"] == "yellow"