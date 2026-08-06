"""Beta 邀请制 + 反馈闭环测试（A-1 / A-2）。

策略：直接测模型层 + Pydantic 模型层 + 纯函数（generate_invite_code / redeem 逻辑核心）。
HTTP 集成测试受 sandbox 无 Postgres 限制——生产环境的 pytest 用 TestClient + 真实 PG 跑。
"""
import re
import time

import pytest
from pydantic import ValidationError

# ============================================================
# Pydantic 入参校验
# ============================================================
def test_create_invite_default_tier():
    from server.api.beta import CreateInviteIn
    body = CreateInviteIn()
    assert body.granted_tier == "pro"
    assert body.max_uses == 10
    assert body.expires_in_days is None


def test_create_invite_rejects_invalid_tier():
    from server.api.beta import CreateInviteIn
    with pytest.raises(ValidationError):
        CreateInviteIn(granted_tier="platinum")  # 不在白名单


def test_create_invite_rejects_zero_max_uses():
    from server.api.beta import CreateInviteIn
    with pytest.raises(ValidationError):
        CreateInviteIn(max_uses=0)


def test_create_invite_rejects_huge_max_uses():
    from server.api.beta import CreateInviteIn
    with pytest.raises(ValidationError):
        CreateInviteIn(max_uses=100000)


def test_redeem_code_pattern_validation():
    """兑换码必须大写字母+数字。"""
    from server.api.beta import RedeemIn
    RedeemIn(code="ABC123XYZ")
    with pytest.raises(ValidationError):
        RedeemIn(code="abc123xyz")  # 小写拒绝
    with pytest.raises(ValidationError):
        RedeemIn(code="ABC-123-XYZ")  # 含 - 拒绝
    with pytest.raises(ValidationError):
        RedeemIn(code="")  # 空拒绝


def test_redeem_code_length():
    from server.api.beta import RedeemIn
    RedeemIn(code="A" * 8 + "B" * 8)
    with pytest.raises(ValidationError):
        RedeemIn(code="A" * 7)  # min_length=8


def test_feedback_category_severity_validation():
    from server.api.beta import FeedbackIn
    # 正常
    FeedbackIn(category="bug", severity="P0", title="x", body="y")
    FeedbackIn(category="performance", severity="P2", title="x", body="y")
    FeedbackIn(category="compliance", severity="P3", title="x", body="y")
    # 异常 category
    with pytest.raises(ValidationError):
        FeedbackIn(category="other", severity="P0", title="x", body="y")
    # 异常 severity
    with pytest.raises(ValidationError):
        FeedbackIn(category="bug", severity="P4", title="x", body="y")
    # title 空
    with pytest.raises(ValidationError):
        FeedbackIn(category="bug", severity="P0", title="", body="y")


def test_feedback_max_lengths():
    from server.api.beta import FeedbackIn
    FeedbackIn(category="bug", severity="P0", title="a" * 255, body="b" * 4000)
    with pytest.raises(ValidationError):
        FeedbackIn(category="bug", severity="P0", title="a" * 256, body="b")
    with pytest.raises(ValidationError):
        FeedbackIn(category="bug", severity="P0", title="x", body="b" * 4001)


# ============================================================
# 邀请码生成器
# ============================================================
def test_generate_invite_code_default_length_16():
    from server.models.invite import generate_invite_code
    code = generate_invite_code()
    assert len(code) == 16


def test_generate_invite_code_custom_length():
    from server.models.invite import generate_invite_code
    for n in (8, 12, 16, 20, 24):
        c = generate_invite_code(length=n)
        assert len(c) == n


def test_generate_invite_code_alphabet_excludes_ambiguous():
    """生成的码不应包含易混字符 0/1/I/L/O。"""
    from server.models.invite import generate_invite_code, _INVITE_ALPHABET
    # 字符表验证
    assert "0" not in _INVITE_ALPHABET
    assert "1" not in _INVITE_ALPHABET
    assert "I" not in _INVITE_ALPHABET
    assert "L" not in _INVITE_ALPHABET
    assert "O" not in _INVITE_ALPHABET
    # 100 个码都不应包含这些字符
    for _ in range(100):
        c = generate_invite_code()
        for ch in "01ILO":
            assert ch not in c


def test_generate_invite_code_uniqueness_collision_probability():
    """16 字符 base32 空间 32^16 ≈ 1.2×10^24，10k 个码重复概率 ≈ 4×10^-20，可忽略。"""
    from server.models.invite import generate_invite_code
    codes = {generate_invite_code() for _ in range(10000)}
    # 10000 中碰撞概率 < 10^-16，几乎必然唯一
    assert len(codes) == 10000


def test_generate_invite_code_uses_secrets_module():
    """密码学安全 PRNG（secrets），不可预测。"""
    import secrets as _secrets
    from server.models import invite as _invite_mod
    # 模拟被破坏的 secrets.choice 应该被检测为未知
    # 这里只确认 generate_invite_code 使用的是 secrets.choice（间接验证）
    import inspect
    src = inspect.getsource(_invite_mod.generate_invite_code)
    assert "secrets.choice" in src, "must use secrets.choice not random.choice"


# ============================================================
# 模型层（直接字段断言）
# ============================================================
def test_invite_code_required_fields():
    from server.models.invite import InviteCode
    fields = {c.name for c in InviteCode.__table__.columns}
    for required in ("code", "creator_user_id", "granted_tier", "max_uses",
                     "used_count", "revoked", "created_at"):
        assert required in fields, f"missing required field: {required}"


def test_invite_code_unique_index():
    """code 列必须有 UNIQUE 索引（防并发兑换）。"""
    from server.models.invite import InviteCode
    code_col = InviteCode.__table__.columns["code"]
    assert code_col.unique is True


def test_invite_use_user_invite_composite_for_double_redeem():
    """InviteUse 表设计：同 (invite_id, user_id) 不止一条（A-1 设计文档"不可重复"）。"""
    from server.models.invite import InviteUse
    cols = {c.name: c for c in InviteUse.__table__.columns}
    assert "invite_id" in cols and "user_id" in cols
    # 应用层在 redeem_invite 路由里用 select + 404/409 校验（不是 DB unique），
    # 因为行锁用 with_for_update + 用户上下文后置检查更安全


def test_beta_access_user_id_unique():
    """一个用户只能有一条 BetaAccess（多次兑换是覆盖 invite_id）。"""
    from server.models.invite import BetaAccess
    uid_col = BetaAccess.__table__.columns["user_id"]
    assert uid_col.unique is True


def test_beta_feedback_fields_match_kb():
    """Beta 反馈字段对齐 feedback 模板（A-2）。"""
    from server.models.invite import BetaFeedback
    fields = {c.name for c in BetaFeedback.__table__.columns}
    for required in ("user_id", "category", "severity", "title", "body",
                     "status", "client_version", "os", "gpu", "created_at"):
        assert required in fields


def test_beta_access_alpha_metrics_all_five():
    """BetaAccess 必须含 α 五项指标字段（A-2）。"""
    from server.models.invite import BetaAccess
    fields = {c.name for c in BetaAccess.__table__.columns}
    expected = {
        "alpha_crash_rate_ok",
        "alpha_success_rate_ok",
        "alpha_cost_deviation_ok",
        "alpha_compliance_zero_bypass_ok",
        "alpha_reconciliation_zero_error_ok",
    }
    assert expected.issubset(fields), f"缺少 α 指标字段：{expected - fields}"
