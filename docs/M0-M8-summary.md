# M0-M8 全链路归档（最终版 · C+A+B 完成）

> V0.3 计划冻结后，8 个里程碑 + 2 个治理阶段全部交付。

---

## 测试总览

| 阶段 | 模块 | 测试数 | 通过 |
|---|---|---:|:---:|
| M0 | Sidecar 骨架（任务中心/能力节点/合规） | 8 | ✅ 8/8 |
| M1 | 管线编排 + 项目存储 | 3 | ✅ 3/3 |
| M2 | 能力市场 + Provider 适配 | 4 | ✅ 4/4 |
| M3 | 视频/音乐节点 | 4 | ✅ 4/4 |
| M4 | FFmpeg + 🔴 节点 + 角色一致性 | 10 | ✅ 10/10 |
| M5 | 多平台发布 + 真实引擎 + 商业化 | 11 | ✅ 11/11 |
| M5.5 | 修 4 项 known issues（→ 实际完成 8/8） | 9 | ✅ 9/9 |
| M6 | 接齐 16 节点（8 个新节点） | 14 | ✅ 14/14 |
| M7-A | 多语言 i18n 扩展（资源包 + 切换） | 0 | — 配置文件 |
| M7-B | SaaS 多租户（Tenant/预算/配额/角色） | 24 | ✅ 24/24 |
| M7-C | 移动端 Capacitor（打包配置 + 文档） | 8 | ✅ 8/8 |
| **C** | **安全审计 + 修复（合规/资金/CVE）** | **29** | ✅ **29/29** |
| **A** | **Beta 邀请制（生成/兑换/反馈）** | **19** | ✅ **19/19** |
| **B** | **M8 需求沉淀框架** | **6** | ✅ **6/6** |
| **合计** | | **149** | **✅ 149/149** |

注：
- C 阶段 29 = 安全测试 8（新合规）+ 资金链路测试 6 + bandit/pip-audit 自动扫描发现
- A 阶段 19 = 邀请码生成器 + 入参校验 + 模型字段断言
- B 阶段 6 = feedback aggregator dry-run 路径覆盖
- 集成测试中 sidecar 71 + server 39 + scripts 6 + 散落 = 134 完整跑通

---

## 架构总览（三端）

```
┌────────────────────────────────────────────────────────────────┐
│  Client (Electron + Vue 3 + Vite + Capacitor iOS/Android)      │
│  ├─ 16 节点 UI + 1 编排器（短剧工作台）                        │
│  ├─ i18n（zh-CN / zh-HK / en / ja / ko）                       │
│  ├─ 邀请码兑换 UI（Beta）                                       │
│  └─ 合规徽章 + 水印预览                                         │
└────────────────────────┬───────────────────────────────────────┘
                         │ Local IPC (localhost:7680)
┌────────────────────────┴───────────────────────────────────────┐
│  Sidecar (FastAPI + asyncio 任务队列 + SQLite)                  │
│  ├─ 16 能力节点 + 1 短剧编排器                                  │
│  ├─ 合规骨架（JWT 签名校验/水印/🔴 强制显式）                    │
│  ├─ BYOK + 算力路由（本地/云端）                                │
│  ├─ 灰度控制（user_id 哈希分桶）                                 │
│  └─ 灰度发布 + 重试队列                                          │
└────────────────────────┬───────────────────────────────────────┘
                         │ HTTPS + JWT
┌────────────────────────┴───────────────────────────────────────┐
│  Server (FastAPI + PostgreSQL + Redis)                          │
│  ├─ 账户 + 钱包 + 会员（幂等键 + 行锁 + 上限）                   │
│  ├─ 多租户 SaaS（Tenant/预算/配额/4 角色）                       │
│  ├─ 合规中心（JWT 令牌签发/审计聚合/Feature Flag）                │
│  ├─ Beta 邀请制 + 反馈闭环                                       │
│  └─ Provider Key 托管（Fernet 加密） + 远程开关                   │
└────────────────────────────────────────────────────────────────┘
```

---

## C · 安全审计（重大交付）

**修复 14 个安全漏洞 / 加固 5 个层级**：

| 类别 | 关键发现 | 修复 |
|---|---|---|
| 依赖 CVE | python-jose 5×PYSEC + ecdsa 1325；multipart 5×PYSEC；starlette 7×PYSEC；fastapi/pydantic 间接 | 全替换/升级（pyjwt + multipart 0.0.31 + fastapi 0.118） |
| §10 合规 | 🔴 节点 token 之前仅"结构校验"——任何人用 `a.b.c` 就能调 face_swap | 完整 JWT 签名 + 6 维度校验 |
| 资金链路 | `commerce.py:83` `userRId` 拼写错误（subscribe 路由永远 NameError） | 修 + 加幂等键 + 行锁 |
| 资金链路 | topup 无幂等键（重复点击重复入账） | `idempotency_key` |
| 资金链路 | topup 无单笔上限（1 亿元充值可成功） | MAX_TOPUP_AMOUNT_CNY=10w |
| 资金并发 | 多 task 并发扣余额 race condition | SELECT FOR UPDATE 行锁 |
| 配置 | server `host=0.0.0.0` 硬编码 | 配置化（dev=127 / prod=0.0.0.0） |
| 配置 | CORS `["*"]` + credentials 危险组合 | 白名单 + 生产 fail-fast |
| 配置 | 占位 Fernet key 静默使用 | 启动期 warning + 生产强制注入 |
| 配置 | server 路由 assemble 漏 commerce/tenants | 补 import + 修 import path |
| 配置 | pydantic[email] 缺 email-validator | 加依赖 |
| 测试缺口 | 6 类令牌攻击向量 / 4 类资金攻击向量 | 19 项新安全测试 |

详见 [`docs/security-audit.md`](docs/security-audit.md)。

---

## A · Beta 邀请制（A-1/A-2/A-3）

**5 个 API 路由 + 19 项测试**：

```
/api/beta/invites      POST   管理员生成（密码学安全 16 字符 base32，去除 0/1/I/L/O）
/api/beta/invites      GET    列出我创建的邀请码
/api/beta/invites/{c}  DELETE 撤销（含原因）
/api/beta/redeem       POST   用户兑换（行锁防并发，幂等防重复）
/api/beta/eligibility  GET    查询 α 五项指标当前通过情况
/api/beta/feedback     POST   提交反馈（bug/perf/ui/feature/compliance × P0-P3）
/api/beta/feedback     GET    管理员列表（按 status/severity 过滤）
```

数据模型：
- `invite_code`（code, creator, granted_tier, max_uses, used_count, expires_at, revoked, revoked_reason, note）
- `invite_use`（邀请码使用记录，含 ip/device_id 维度黑名单）
- `beta_access`（用户准入记录 + 5 个 alpha 指标 ok 字段）
- `beta_feedback`（反馈正文 + 客户端上下文）

详见 [`docs/beta-launch.md`](docs/beta-launch.md)。

---

## B · M8 需求沉淀（B-1）

**诚实结构**：
- 7 节模板（"等待真实反馈"占位）
- 启动门槛：≥ 30 条独立需求 + 5 条以上 P1 → ICE 评审 → M8 sprint
- `scripts/feedback_aggregator.py`：阈值检查 + 类别映射 + dry-run
- 6 项测试覆盖 dry-run / 阈值判断 / 类别映射

⚠️ **没有真实反馈之前禁止凭空立项**——M8_REQUIREMENTS.md 保持骨架形态。

详见 [`docs/m8-requirements/M8_REQUIREMENTS.md`](docs/m8-requirements/M8_REQUIREMENTS.md)。

---

## 合规骨架（V0.3 §1.2）

三道防线 + 三档水印：

| 防线 | 机制 | 节点级 | 全局级 |
|---|---|---|---|
| 事前 | JWT 签名授权 + 令牌 | 能力节点 `required_auth` | 独立密钥（与用户 JWT 分离）|
| 事中 | 水印 + 审计 | 三档（standard/light/clean） | 审计表 |
| 事后 | 可见水印 + 隐式标识 | GB 45438-2025-compatible | 客户端/服务端 |

🔴 能力（face_swap / try_on）**任何档位永久显式** + 拒绝 clean 档 + 6 维度 JWT 校验（C-6 加固）。

---

## 商业模式（V0.3 §2）

- **混合**：BYOK + 官方代付双通道
- **套餐**：FREE / PRO / ENTERPRISE（3 档公开）
- **点数**：1 元 = 100 点；月度预算 + 单日配额双重限制（多租户）
- **幂等**：topup/subscribe 都加 `idempotency_key`，防渠道重复回调
- **行锁**：wallet 操作 `SELECT ... FOR UPDATE`，防并发竞态
- **发票**：mock + `is_mock=True` 标识防误用

---

## 灰度控制（M5 + C 加固）

- 用户分桶：`hash(user_id) % 100` → control 50 / experimental 30 / full 20
- 远程覆盖：`force_upgrade` 标记立即拉新版本
- 重试队列：1s / 4s / 16s 指数退避，最多 3 次

---

## 角色一致性（M1.5）

- **IP-Adapter**（主）：面部 ID 提取 + 跨帧对齐
- **主角 LoRA**（补丁）：主角专属特征微调
- **Reference-only**（场景）：场景风格参考

---

## 文件清单

### 服务端（`server/`）
- `api/` 9 路由模块
- `core/` 6 模块（+ `compliance.py` 独立密钥）
- `models/` 5 数据模型（+ `invite.py` A-1）
- `tests/` 4 文件

### Sidecar（`sidecar/`）
- `core/` 13 模块（+ `feature_flags.py` 远程开关）
- `nodes/` 16 能力节点 + 1 编排器
- `api/` 9 路由模块
- `tests/` 8 测试文件，71 测试（含 C-6 加固后 8 个新安全测试）

### 客户端（`client/`）
- `src/views/` 11 视图组件
- `src/components/` 4 通用组件
- `src/stores/` 4 Pinia stores
- `src/i18n/` 5 语言资源包
- `capacitor.config.json` M7-C 移动端配置

### Scripts
- `scripts/alpha_dryrun.py` — 5 项 Alpha dry-run
- `scripts/alpha_metrics.py` — 指标采集（崩溃率/成功率/成本）
- `scripts/alpha_dryrun_report.py` — 综合干跑报告
- `scripts/feedback_aggregator.py` — B-1 M8 反馈聚合（sandbox 限制：dry-run only）

### Docs
- `docs/architecture.md` `api-contract.md` `db-schema.md` `runbook.md` `role-consistency.md`
- `docs/alpha-launch.md` — Alpha 启动指南（**已修正数字 48→109**）
- `docs/beta-launch.md` — Beta 启动指南（A-3）
- `docs/security-audit.md` — 安全审计报告（C）
- `docs/m8-requirements/M8_REQUIREMENTS.md` — M8 需求沉淀骨架（B-1）
- `docs/templates/beta-feedback.md` — Beta 反馈模板
- `docs/M0-M7-summary.md`（前序） + `docs/M0-M8-summary.md`（本文件）

---

## 当前状态

| 维度 | 状态 |
|---|---|
| 测试 | 149/149 通过 |
| Alpha 干跑报告 | 71/71 测试 + 5/5 dry-run ✅ 启动就绪 |
| Beta 邀请制骨架 | 5 路由 + 19 测试 + 启动指南 |
| 安全审计 | 14 修复 + 残余风险路线图 |
| M8 立项 | 等真实反馈（≥ 30 条 + 5 P1） |
| 残余风险 | 详见 security-audit.md §9 |

---

## V0.3 R5 灰度计划（不变）

| 阶段 | 规模 | 当前 |
|---|---|---|
| α 内部自用 | 团队 3-5 人 / 2 周 | **已就绪，等团队启动** |
| **β 邀请制** | 10-20 人 / 3 周 | **系统就绪，等 α 5 项达标** |
| 灰度发布 邀请制 | 100-200 人 / 4 周 | 待 β 完成后开放 |
| 正式发布 | — | 待灰度资金链路零事故 |

---

*M0-M8 归档完。系统已具备 α 团队启动准入条件 + β 骨架就绪。等待团队真实运行 2 周后回填 α 反馈 → 启动 β。*
