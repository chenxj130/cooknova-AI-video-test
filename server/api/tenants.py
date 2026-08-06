"""
M7-B 多租户 API 路由：
- 创建租户、加入成员、查询用量
- 所有路由强制 tenant_id 上下文（通过 Depends(get_tenant_ctx)）
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..core.tenant import (
    TenantContext, MemberRole, TenantPlan,
    TENANT_REGISTRY, resolve_context, Tenant,
)

router = APIRouter(prefix="/api/v1/tenants", tags=["tenants"])


def get_tenant_ctx(tenant_id: str, user_id: str) -> TenantContext:
    """依赖注入：从 header 拿 user_id，从 path 拿 tenant_id。"""
    try:
        return resolve_context(user_id, tenant_id)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))


class CreateTenantReq(BaseModel):
    slug: str
    name: str
    plan: TenantPlan = TenantPlan.FREE


class AddMemberReq(BaseModel):
    user_id: str
    role: MemberRole


@router.post("")
def create_tenant(req: CreateTenantReq, owner_id: str):
    """创建租户（owner_id 由 JWT 提供，骨架用 header/参数）。"""
    try:
        t = TENANT_REGISTRY.create_tenant(slug=req.slug, name=req.name, plan=req.plan)
        TENANT_REGISTRY.add_member(user_id=owner_id, tenant_id=t.id, role=MemberRole.OWNER)
        return t.to_dict()
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.get("/{tenant_id}")
def get_tenant(tenant_id: str, ctx: TenantContext = Depends(get_tenant_ctx)):
    """查询租户详情（必须为成员）。"""
    return ctx.tenant.to_dict()


@router.post("/{tenant_id}/members")
def add_member(tenant_id: str, req: AddMemberReq,
               ctx: TenantContext = Depends(get_tenant_ctx)):
    """加入成员（仅 owner/admin）。"""
    if not ctx.can_admin():
        raise HTTPException(status_code=403, detail="仅 owner/admin 可加成员")
    try:
        m = TENANT_REGISTRY.add_member(req.user_id, tenant_id, req.role)
        return {"user_id": m.user_id, "tenant_id": m.tenant_id, "role": m.role.value}
    except (ValueError, PermissionError) as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{tenant_id}/members")
def list_members(tenant_id: str, ctx: TenantContext = Depends(get_tenant_ctx)):
    """成员列表（必须为成员）。"""
    members = TENANT_REGISTRY.list_members(tenant_id)
    return [{"user_id": m.user_id, "role": m.role.value, "joined_at": m.joined_at}
            for m in members]


class ConsumeReq(BaseModel):
    points: int
    month_key: str
    day_key: str


@router.post("/{tenant_id}/consume")
def consume(tenant_id: str, req: ConsumeReq,
            ctx: TenantContext = Depends(get_tenant_ctx)):
    """扣减配额/预算（写入任务时调用）。"""
    if not ctx.can_write():
        raise HTTPException(status_code=403, detail="readonly 无消费权限")
    ok, reason = TENANT_REGISTRY.try_consume(tenant_id, req.points,
                                             req.month_key, req.day_key)
    if not ok:
        raise HTTPException(status_code=429, detail=reason)
    quota = TENANT_REGISTRY.get_quota(tenant_id, req.day_key)
    budget = TENANT_REGISTRY.get_budget(tenant_id, req.month_key)
    return {
        "ok": True,
        "quota_used": quota.used,
        "budget_used": budget.used,
        "month_key": req.month_key,
        "day_key": req.day_key,
    }


@router.get("/{tenant_id}/usage")
def usage(tenant_id: str, month_key: str, day_key: str,
          ctx: TenantContext = Depends(get_tenant_ctx)):
    """查询用量。"""
    quota = TENANT_REGISTRY.get_quota(tenant_id, day_key)
    budget = TENANT_REGISTRY.get_budget(tenant_id, month_key)
    return {
        "tenant_id": tenant_id,
        "plan": ctx.tenant.plan.value,
        "monthly_budget": ctx.tenant.budget(),
        "month_used": budget.used,
        "daily_quota": ctx.tenant.daily_quota(),
        "day_used": quota.used,
    }