"""M7-B 多租户测试。"""
from __future__ import annotations

import sys
sys.path.insert(0, "/sandbox/workspace/ai-platform/server")
sys.path.insert(0, "/sandbox/workspace/ai-platform/shared/python")

from core.tenant import (
    TenantRegistry, TenantPlan, MemberRole,
    PLAN_MONTHLY_BUDGET, PLAN_DAILY_QUOTA, PLAN_MAX_SEATS,
    resolve_context, TENANT_REGISTRY,
)


class TestPlanBudgets:
    """§1 各套餐的预算/配额/席位配置合理。"""

    def test_free_has_budget(self):
        assert PLAN_MONTHLY_BUDGET[TenantPlan.FREE] == 1000
        assert PLAN_DAILY_QUOTA[TenantPlan.FREE] == 100
        assert PLAN_MAX_SEATS[TenantPlan.FREE] == 1

    def test_pro_5x_free(self):
        assert PLAN_MONTHLY_BUDGET[TenantPlan.PRO] == 50000
        assert PLAN_DAILY_QUOTA[TenantPlan.PRO] == 3000
        assert PLAN_MAX_SEATS[TenantPlan.PRO] == 1

    def test_team_supports_5_seats(self):
        assert PLAN_MAX_SEATS[TenantPlan.TEAM] == 5

    def test_enterprise_unlimited(self):
        assert PLAN_MONTHLY_BUDGET[TenantPlan.ENTERPRISE] == 0  # 0 = 不限
        assert PLAN_DAILY_QUOTA[TenantPlan.ENTERPRISE] == 0
        assert PLAN_MAX_SEATS[TenantPlan.ENTERPRISE] == 0


class TestTenantCRUD:
    """§2 Tenant 创建/查询/归档。"""

    def setup_method(self):
        self.reg = TenantRegistry()

    def test_create_tenant(self):
        t = self.reg.create_tenant("acme", "Acme Inc", TenantPlan.PRO)
        assert t.slug == "acme"
        assert t.plan == TenantPlan.PRO
        assert t.is_active()

    def test_duplicate_slug_rejected(self):
        self.reg.create_tenant("dup", "X")
        try:
            self.reg.create_tenant("dup", "Y")
        except ValueError:
            return
        raise AssertionError("应该抛 ValueError")

    def test_suspend_blocks_consume(self):
        t = self.reg.create_tenant("s", "S")
        self.reg.suspend_tenant(t.id)
        ok, reason = self.reg.try_consume(t.id, 10, "2026-08", "2026-08-06")
        assert not ok
        assert "状态" in reason

    def test_archive_works(self):
        t = self.reg.create_tenant("a", "A")
        assert self.reg.archive_tenant(t.id)
        assert t.status.value == "archived"


class TestMembership:
    """§3 用户与租户的成员关系。"""

    def setup_method(self):
        self.reg = TenantRegistry()
        self.t = self.reg.create_tenant("team1", "Team1", TenantPlan.TEAM)

    def test_add_owner(self):
        m = self.reg.add_member("alice", self.t.id, MemberRole.OWNER)
        assert m.role == MemberRole.OWNER

    def test_seat_limit_blocks_overflow(self):
        self.reg.add_member("u1", self.t.id, MemberRole.MEMBER)
        self.reg.add_member("u2", self.t.id, MemberRole.MEMBER)
        self.reg.add_member("u3", self.t.id, MemberRole.MEMBER)
        self.reg.add_member("u4", self.t.id, MemberRole.MEMBER)
        # 第 5 个：TEAM 限 5
        try:
            self.reg.add_member("u5", self.t.id, MemberRole.MEMBER)
            self.reg.add_member("u6", self.t.id, MemberRole.MEMBER)  # 应抛
        except PermissionError:
            return
        raise AssertionError("应该超席位抛错")

    def test_user_tenants_listing(self):
        self.reg.add_member("bob", self.t.id, MemberRole.MEMBER)
        t2 = self.reg.create_tenant("team2", "T2")
        self.reg.add_member("bob", t2.id, MemberRole.MEMBER)
        tenants = self.reg.user_tenants("bob")
        assert len(tenants) == 2

    def test_unknown_tenant_rejected(self):
        try:
            self.reg.add_member("x", "t_nonexistent", MemberRole.MEMBER)
        except ValueError:
            return
        raise AssertionError("应抛 ValueError")


class TestBudgetAndQuota:
    """§4 月度预算 + 日配额扣减。"""

    def setup_method(self):
        self.reg = TenantRegistry()
        self.t = self.reg.create_tenant("q", "Q", TenantPlan.PRO)  # 50000/月, 3000/日

    def test_consume_within_quota(self):
        ok, _ = self.reg.try_consume(self.t.id, 500, "2026-08", "2026-08-06")
        assert ok

    def test_daily_quota_blocks(self):
        # 3000 单日上限
        self.reg.try_consume(self.t.id, 2999, "2026-08", "2026-08-06")
        ok, reason = self.reg.try_consume(self.t.id, 2, "2026-08", "2026-08-06")
        assert not ok
        assert "日配额" in reason

    def test_monthly_budget_blocks(self):
        # 50000 月上限
        # 用同一天但分多天增加
        self.reg.try_consume(self.t.id, 3000, "2026-08", "2026-08-01")
        for d in range(2, 17):  # 第2-16天 * 3000 = 45000 + 第1天 3000 = 48000
            ok, _ = self.reg.try_consume(self.t.id, 3000, "2026-08", f"2026-08-{d:02d}")
            assert ok, f"day {d} should succeed"
        # 第17天再加 3000：累计 51000 超
        ok, reason = self.reg.try_consume(self.t.id, 3000, "2026-08", "2026-08-18")
        assert not ok
        assert "月预算" in reason

    def test_negative_points_rejected(self):
        ok, reason = self.reg.try_consume(self.t.id, -1, "2026-08", "2026-08-06")
        assert not ok


class TestEnterpriseUnlimited:
    """§5 企业套餐无上限。"""

    def setup_method(self):
        self.reg = TenantRegistry()
        self.t = self.reg.create_tenant("ent", "E", TenantPlan.ENTERPRISE)

    def test_huge_consume_works(self):
        ok, _ = self.reg.try_consume(self.t.id, 1_000_000, "2026-08", "2026-08-06")
        assert ok

    def test_unlimited_seats(self):
        # 加 100 个成员不抛错
        for i in range(100):
            self.reg.add_member(f"u{i}", self.t.id, MemberRole.MEMBER)


class TestContextResolution:
    """§6 上下文解析（中间件）。"""

    def setup_method(self):
        self.reg = TenantRegistry()
        self.t = self.reg.create_tenant("ctx", "C")
        self.reg.add_member("alice", self.t.id, MemberRole.MEMBER)

    def test_resolve_ok(self):
        ctx = resolve_context("alice", self.t.id, registry=self.reg)
        assert ctx.user_id == "alice"
        assert ctx.tenant_id == self.t.id
        assert ctx.can_write() is True
        assert ctx.can_admin() is False

    def test_non_member_blocked(self):
        try:
            resolve_context("bob", self.t.id, registry=self.reg)
        except PermissionError:
            return
        raise AssertionError("应拒绝非成员")

    def test_unknown_tenant(self):
        try:
            resolve_context("alice", "t_fake", registry=self.reg)
        except PermissionError:
            return
        raise AssertionError("应拒绝未知 tenant")

    def test_suspended_tenant_blocks(self):
        self.reg.suspend_tenant(self.t.id)
        try:
            resolve_context("alice", self.t.id, registry=self.reg)
        except PermissionError as e:
            assert "状态" in str(e)
            return
        raise AssertionError("应拒绝 suspended tenant")


class TestRoleMatrix:
    """§7 角色权限矩阵。"""

    def test_owner_can_admin(self):
        ctx_owners = []
        reg = TenantRegistry()
        t = reg.create_tenant("r", "R")
        m = reg.add_member("owner", t.id, MemberRole.OWNER)
        ctx = resolve_context("owner", t.id, registry=reg)
        assert ctx.can_admin() is True
        assert ctx.can_write() is True

    def test_readonly_cannot_write(self):
        reg = TenantRegistry()
        t = reg.create_tenant("r2", "R2")
        reg.add_member("ro", t.id, MemberRole.READONLY)
        ctx = resolve_context("ro", t.id, registry=reg)
        assert ctx.can_admin() is False
        assert ctx.can_write() is False