"""
M7-B: SaaS 多租户骨架（Server）。
- Tenant 数据模型（id / slug / plan / status / 月度预算 / 单日配额）
- UserMembership（user ↔ tenant 多对多，role: owner / admin / member / readonly）
- BudgetTracker（月度预算扣减；超额度 → 拒绝新请求）
- QuotaTracker（单日配额；超配额 → 拒绝）
- tenant_context 中间件（FastAPI Depends：从 JWT 拿当前 user + tenant）
- 隔离规则：所有"按 tenant 维度"的查询必须带 tenant_id 过滤
"""
from __future__ import annotations

import enum
import time
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Tuple


class TenantPlan(str, enum.Enum):
    FREE = "free"          # ¥0, 1000 点/月
    PRO = "pro"            # ¥199, 50000 点/月
    TEAM = "team"          # ¥999, 300000 点/月 + 5 子席位
    ENTERPRISE = "enterprise"  # 私有议价


class TenantStatus(str, enum.Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    ARCHIVED = "archived"


class MemberRole(str, enum.Enum):
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"
    READONLY = "readonly"


# 月度预算（点数）
PLAN_MONTHLY_BUDGET: Dict[TenantPlan, int] = {
    TenantPlan.FREE: 1000,
    TenantPlan.PRO: 50000,
    TenantPlan.TEAM: 300000,
    TenantPlan.ENTERPRISE: 0,  # 0 = 不限
}

# 单日配额（点数）
PLAN_DAILY_QUOTA: Dict[TenantPlan, int] = {
    TenantPlan.FREE: 100,
    TenantPlan.PRO: 3000,
    TenantPlan.TEAM: 15000,
    TenantPlan.ENTERPRISE: 0,  # 0 = 不限
}

# 席位上限
PLAN_MAX_SEATS: Dict[TenantPlan, int] = {
    TenantPlan.FREE: 1,
    TenantPlan.PRO: 1,
    TenantPlan.TEAM: 5,
    TenantPlan.ENTERPRISE: 0,  # 0 = 不限
}


@dataclass
class Tenant:
    id: str
    slug: str
    name: str
    plan: TenantPlan = TenantPlan.FREE
    status: TenantStatus = TenantStatus.ACTIVE
    created_at: float = field(default_factory=time.time)
    metadata: Dict[str, str] = field(default_factory=dict)

    def budget(self) -> int:
        return PLAN_MONTHLY_BUDGET[self.plan]

    def daily_quota(self) -> int:
        return PLAN_DAILY_QUOTA[self.plan]

    def max_seats(self) -> int:
        return PLAN_MAX_SEATS[self.plan]

    def is_active(self) -> bool:
        return self.status == TenantStatus.ACTIVE

    def to_dict(self) -> dict:
        d = asdict(self)
        d["plan"] = self.plan.value
        d["status"] = self.status.value
        return d


@dataclass
class UserMembership:
    user_id: str
    tenant_id: str
    role: MemberRole
    joined_at: float = field(default_factory=time.time)


@dataclass
class BudgetTracker:
    """月度预算消费记录（每次扣减）。"""
    tenant_id: str
    month_key: str  # YYYY-MM
    used: int = 0

    def can_consume(self, points: int, registry: "TenantRegistry") -> bool:
        if not isinstance(points, int) or points < 0:
            return False
        tenant = registry.get_tenant(self.tenant_id)
        if not tenant:
            return False
        budget = tenant.budget()
        if budget == 0:
            return True
        return self.used + points <= budget

    def consume(self, points: int, registry: "TenantRegistry") -> bool:
        if not self.can_consume(points, registry):
            return False
        self.used += points
        return True


@dataclass
class QuotaTracker:
    """单日配额消费记录。"""
    tenant_id: str
    day_key: str  # YYYY-MM-DD
    used: int = 0

    def can_consume(self, points: int, registry: "TenantRegistry") -> bool:
        tenant = registry.get_tenant(self.tenant_id)
        if not tenant:
            return False
        quota = tenant.daily_quota()
        if quota == 0:
            return True
        return self.used + points <= quota

    def consume(self, points: int, registry: "TenantRegistry") -> bool:
        if not self.can_consume(points, registry):
            return False
        self.used += points
        return True


# ---------- 全局注册表（生产用 Postgres + Redis，本骨架用 in-memory） ----------

class TenantRegistry:
    """Tenant 注册表：内存存储，支持多租户。"""

    def __init__(self) -> None:
        self._tenants: Dict[str, Tenant] = {}
        self._memberships: Dict[Tuple[str, str], UserMembership] = {}
        self._budgets: Dict[Tuple[str, str], BudgetTracker] = {}
        self._quotas: Dict[Tuple[str, str], QuotaTracker] = {}

    def create_tenant(self, slug: str, name: str, plan: TenantPlan = TenantPlan.FREE,
                      metadata: Optional[Dict[str, str]] = None) -> Tenant:
        if any(t.slug == slug for t in self._tenants.values()):
            raise ValueError(f"slug 已存在：{slug}")
        tid = f"t_{slug}_{int(time.time() * 1000)}"
        t = Tenant(id=tid, slug=slug, name=name, plan=plan,
                   metadata=metadata or {})
        self._tenants[tid] = t
        return t

    def get_tenant(self, tenant_id: str) -> Optional[Tenant]:
        return self._tenants.get(tenant_id)

    def list_tenants(self) -> List[Tenant]:
        return list(self._tenants.values())

    def archive_tenant(self, tenant_id: str) -> bool:
        t = self._tenants.get(tenant_id)
        if not t:
            return False
        t.status = TenantStatus.ARCHIVED
        return True

    def suspend_tenant(self, tenant_id: str) -> bool:
        t = self._tenants.get(tenant_id)
        if not t or t.status == TenantStatus.ARCHIVED:
            return False
        t.status = TenantStatus.SUSPENDED
        return True

    def add_member(self, user_id: str, tenant_id: str, role: MemberRole) -> UserMembership:
        if tenant_id not in self._tenants:
            raise ValueError("tenant 不存在")
        t = self._tenants[tenant_id]
        seats = t.max_seats()
        current = sum(1 for m in self._memberships.values() if m.tenant_id == tenant_id)
        if seats > 0 and current >= seats:
            raise PermissionError(f"席位已满 ({seats})，请升级套餐")
        m = UserMembership(user_id=user_id, tenant_id=tenant_id, role=role)
        self._memberships[(user_id, tenant_id)] = m
        return m

    def list_members(self, tenant_id: str) -> List[UserMembership]:
        return [m for m in self._memberships.values() if m.tenant_id == tenant_id]

    def user_tenants(self, user_id: str) -> List[Tenant]:
        return [self._tenants[m.tenant_id]
                for m in self._memberships.values()
                if m.user_id == user_id and m.tenant_id in self._tenants]

    def get_membership(self, user_id: str, tenant_id: str) -> Optional[UserMembership]:
        return self._memberships.get((user_id, tenant_id))

    def get_budget(self, tenant_id: str, month_key: str) -> BudgetTracker:
        key = (tenant_id, month_key)
        if key not in self._budgets:
            self._budgets[key] = BudgetTracker(tenant_id=tenant_id, month_key=month_key)
        return self._budgets[key]

    def get_quota(self, tenant_id: str, day_key: str) -> QuotaTracker:
        key = (tenant_id, day_key)
        if key not in self._quotas:
            self._quotas[key] = QuotaTracker(tenant_id=tenant_id, day_key=day_key)
        return self._quotas[key]

    def try_consume(self, tenant_id: str, points: int,
                    month_key: str, day_key: str) -> Tuple[bool, str]:
        """检查并扣减：日配额 → 月预算 → 失败回退。"""
        if points < 0:
            return False, "points 必须非负"
        t = self.get_tenant(tenant_id)
        if not t:
            return False, "tenant 不存在"
        if not t.is_active():
            return False, f"tenant 状态：{t.status.value}"
        quota = self.get_quota(tenant_id, day_key)
        if not quota.can_consume(points, self):
            return False, "日配额超限"
        budget = self.get_budget(tenant_id, month_key)
        if not budget.can_consume(points, self):
            return False, "月预算超限"
        quota.consume(points, self)
        budget.consume(points, self)
        return True, "ok"


# 全局单例（生产替换为 Postgres + Redis）
TENANT_REGISTRY = TenantRegistry()


# ---------- 上下文传递 ----------

@dataclass
class TenantContext:
    user_id: str
    tenant_id: str
    role: MemberRole
    tenant: Tenant

    def can_admin(self) -> bool:
        return self.role in (MemberRole.OWNER, MemberRole.ADMIN)

    def can_write(self) -> bool:
        return self.role in (MemberRole.OWNER, MemberRole.ADMIN, MemberRole.MEMBER)


def resolve_context(user_id: str, tenant_id: str,
                    registry: Optional[TenantRegistry] = None) -> TenantContext:
    """解析租户上下文（失败抛 PermissionError）。

    registry 默认用全局单例；测试可注入本地实例。
    """
    reg = registry or TENANT_REGISTRY
    t = reg.get_tenant(tenant_id)
    if not t:
        raise PermissionError("tenant 不存在")
    m = reg.get_membership(user_id, tenant_id)
    if not m:
        raise PermissionError("非 tenant 成员")
    if not t.is_active():
        raise PermissionError(f"tenant 状态：{t.status.value}")
    return TenantContext(user_id=user_id, tenant_id=tenant_id, role=m.role, tenant=t)