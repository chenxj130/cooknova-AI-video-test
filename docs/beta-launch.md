# Beta 启动指南（V0.3 R5+ → β 准入）

> **Beta 阶段**: 熟人邀请 + 真实创作场景（V0.3 §4 R5 第二轮）
> **目标**: 10-20 人，3 周；重点压测双通道计费对账 + Mac 降级路由
> **进入条件**: α 五项指标全部达标（崩溃率/成功率/成本/合规/对账）

---

## 1. Beta 准入门槛（必须全部满足）

| # | 指标 | 阈值 | 数据源 |
|---|------|------|--------|
| 1 | 客户端崩溃率 | < 0.5% | `python3 scripts/alpha_metrics.py --since ... --until ...` |
| 2 | 云端任务成功率 | ≥ 95%（本地 ≥ 90%） | 同上 |
| 3 | 成本预估偏差 | < 20% | 同上 + pricing 中心 |
| 4 | 🔴 合规链路绕过次数 | 0 | 审计报表 + dry-run |
| 5 | 资金对账差错 | 0 | `/api/commerce/reconciliation` + 月度对账脚本 |

**任一指标未达标 → 不进入 Beta，回到 α 修复。**

---

## 2. 启动流程

### 2.1 前置
- [ ] α 五项指标全部达标（按 §1）
- [ ] 安全审计 P1 项完成（详见 `docs/security-audit.md §9`）
- [ ] 邀请码白名单（10-20 个真实熟人 user_id）

### 2.2 邀请码生成
```bash
# 每个内推人登录后访问 /api/beta/invites 创建
# 或用管理员 token 直接调 HTTP API
curl -X POST http://127.0.0.1:8000/api/beta/invites \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"granted_tier":"pro","max_uses":10,"expires_in_days":30,"note":"同事XX-熟人圈"}'

# 响应示例
{
  "code": "K7P9Q2X8J4N5M6RA",
  "granted_tier": "pro",
  "max_uses": 10,
  "used_count": 0,
  "expires_at": "2026-09-05T...",
  "revoked": false,
  "note": "同事XX-熟人圈",
  "created_at": "..."
}
```

### 2.3 用户兑换
新用户（已注册）拿到邀请码后：
```bash
curl -X POST http://127.0.0.1:8000/api/beta/redeem \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"code":"K7P9Q2X8J4N5M6RA","ip":"1.2.3.4","device_id":"mac-abc123"}'

# 响应
{
  "ok": true,
  "granted_tier": "pro",
  "alpha_metrics_required": ["crash_rate_ok", ...],
  "alpha_metrics_passed": {"crash_rate_ok": true, ...},
  "invite_remaining_uses": 9
}
```

### 2.4 准入自动完成
- α 五项指标会由 admin 在后台手工复核脚本结果后 mark（详见 §3）
- 全部通过后用户的 `is_eligible` 自动转 True

---

## 3. admin 准入指标标记

**当前为手工 + 一次性脚本**（admin RBAC 在 β 灰度阶段强化）：

```python
# scripts/beta_admin_verify.py
import asyncio, sys
sys.path.insert(0, "server")
from server.core.db import SessionLocal
from server.models import BetaAccess, User
from sqlalchemy import select

async def mark(user_id: int, **metrics: bool):
    async with SessionLocal() as db:
        access = (await db.execute(
            select(BetaAccess).where(BetaAccess.user_id == user_id).with_for_update()
        )).scalar_one_or_none()
        if not access:
            print(f"user {user_id} has no BetaAccess"); return
        for k, v in metrics.items():
            setattr(access, f"alpha_{k}_ok", v)
        await db.commit()
        print(f"user {user_id} alpha metrics updated: {metrics}")

# 用法示例
asyncio.run(mark(
    user_id=42,
    crash_rate=True, success_rate=True, cost_deviation=True,
    compliance_zero_bypass=True, reconciliation_zero_error=True,
))
```

**未来**（β 期间）：实现 admin RBAC + REST endpoint `/api/beta/admin/verify`，从 α_metrics 报告自动同步。

---

## 4. 反馈闭环

### 4.1 用户提交
模板：`docs/templates/beta-feedback.md`（与 alpha-feedback.md 结构对齐）

HTTP API：
```bash
curl -X POST http://127.0.0.1:8000/api/beta/feedback \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "category":"performance","severity":"P2",
    "title":"image_gen 4K 渲染延迟高",
    "body":"在 RTX 4090 上 4K 渲染约 8s，超出预期。希望加 priority queue 切换",
    "client_version":"0.3.0","os":"macOS 14.5","gpu":"RTX 4090"
  }'
```

### 4.2 admin 收集与分类
```bash
# 按严重度过滤
curl "http://127.0.0.1:8000/api/beta/feedback?severity=P0" -H "Authorization: Bearer $ADMIN_TOKEN"
curl "http://127.0.0.1:8000/api/beta/feedback?status=open"
```

P0 → 24h 内响应 / P1 → 72h / P2 → 1 周迭代 / P3 → 灰度期间累计。

---

## 5. 黑名单机制

**触发条件**（任一）：
- 用同一个 user 重复兑换多个邀请码（已用应用层校验拒绝）
- IP / device_id 进入全平台风控名单（外部导入）
- β 期间严重违规（如发布 🔴 合成内容到公开平台未带水印）

admin 调用（暂手工脚本）：
```python
# scripts/beta_blacklist.py
async def blacklist_user(user_id: int, reason: str):
    async with SessionLocal() as db:
        access = (await db.execute(
            select(BetaAccess).where(BetaAccess.user_id == user_id).with_for_update()
        )).scalar_one_or_none()
        if access:
            access.blacklisted = True
            access.blacklist_reason = reason[:255]
            await db.commit()
```

---

## 6. 退出 β 的判定（进入 V0.3 §4 R5 第三轮灰度发布）

| 维度 | β 退出门槛 |
|---|---|
| 对账差错 | 0 笔 |
| P1 级缺陷 | 全部清零 |
| NPS（内部 5 分制） | ≥ 3.5 |
| 资金链路零事故 | 必须 |

满足后启动"邀请制 100-200 人"灰度发布（V0.3 §4 R5 第 105 行）。

---

## 7. 与 α 的关键差异

| 维度 | α (5-10 人) | β (10-20 人) |
|------|-------------|---------------|
| 准入 | 仅团队内部 | 邀请码 + α 五项达标 |
| 计费 | 全 mock | mock（生产对接准备） |
| 反馈 | 每日站会 | 工单系统 + 反馈 API |
| 资金 | 仅对账演练 | 双通道压测（mock） |
| 黑名单 | 无 | IP + device + user 三维 |
| Mac 降级路由 | 仅记录 | 正式压测 M-series 降级路径 |
| Provider Key | 团队共享 1 个 Key | 每用户 BYOK + 官方代付双通道 |

---

*Beta 启动指南完。下一步：执行 §1 五项指标校验 → 全部达标 → 生成首批邀请码 → 启动 β。*
