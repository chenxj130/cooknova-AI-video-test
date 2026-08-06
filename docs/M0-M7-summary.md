# M0-M7 全链路归档（最终版）

> V0.3 计划冻结后，6 个里程碑 + 1 个扩展里程碑全部交付。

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
| **M7-A** | **多语言 i18n 扩展**（资源包 + 切换） | 0 | — 配置文件 |
| **M7-B** | **SaaS 多租户**（Tenant/预算/配额/角色） | 24 | ✅ 24/24 |
| **M7-C** | **移动端 Capacitor**（打包配置 + 文档） | 8 | ✅ 8/8 |
| **合计** | | **95** | **✅ 95/95** |

## 架构总览（三端）

```
┌────────────────────────────────────────────────────────────────┐
│  Client (Electron + Vue 3 + Vite)                              │
│  ├─ 16 节点 UI + 1 编排器（短剧工作台）                        │
│  ├─ i18n（zh-CN / zh-HK / en / ja / ko）                       │
│  ├─ Capacitor 移动端打包（iOS + Android）                       │
│  └─ BYOK Key 管理 + 水印 UI + 合规徽章                          │
└────────────────────────┬───────────────────────────────────────┘
                         │ Local IPC (localhost:9527)
┌────────────────────────┴───────────────────────────────────────┐
│  Sidecar (FastAPI + asyncio 任务队列 + SQLite)                  │
│  ├─ 16 能力节点 + 1 短剧编排器                                  │
│  ├─ 合规骨架（审计/水印/🔴 强制显式）                            │
│  ├─ BYOK + 算力路由（本地/云端）                                │
│  ├─ 灰度控制（user_id 哈希分桶）                                 │
│  └─ 灰度发布 + 重试队列                                          │
└────────────────────────┬───────────────────────────────────────┘
                         │ HTTPS + JWT
┌────────────────────────┴───────────────────────────────────────┐
│  Server (FastAPI + PostgreSQL + Redis)                          │
│  ├─ 多租户 SaaS（Tenant/预算/配额/4 角色）                       │
│  ├─ 商业化（钱包/会员/发票/对账）                                │
│  ├─ 合规（GB 45438-2025 标识/审计/水印）                         │
│  └─ Provider Key 托管 + 远程开关                                 │
└────────────────────────────────────────────────────────────────┘
```

## 合规骨架（V0.3 §1.2）

三道防线 + 三档水印：

| 防线 | 机制 | 节点级 | 全局级 |
|---|---|---|---|
| 事前 | 授权 + 令牌 | 能力节点 `required_auth` | JWT |
| 事中 | 水印 + 审计 | 三档（standard/light/clean） | 审计表 |
| 事后 | 可见水印 + 隐式标识 | GB 45438-2025 标识符 | 客户端/服务端 |

🔴 能力（face_swap / try_on）**任何档位永久显式** + 拒绝 clean 档。

## 商业模式（V0.3 §2）

- **混合**：BYOK（自带 Key）+ 官方代付（点数钱包）
- **套餐**：FREE / PRO / TEAM / ENTERPRISE（4 档）
- **点数**：1 元 = 100 点；月度预算 + 单日配额双重限制
- **发票**：mock + `is_mock=True` 标识防误用

## 灰度控制（M5）

- 用户分桶：`hash(user_id) % 100` → control 50 / experimental 30 / full 20
- 远程覆盖：`force_upgrade` 标记立即拉新版本
- 重试队列：1s / 4s / 16s 指数退避，最多 3 次

## 角色一致性（M1.5）

- **IP-Adapter**（主）：面部 ID 提取 + 跨帧对齐
- **主角 LoRA**（补丁）：主角专属特征微调
- **Reference-only**（场景）：场景风格参考

## 文件清单

### 客户端（`client/`）
- `src/views/` 11 视图组件
- `src/components/` 4 通用组件
- `src/stores/` 4 Pinia stores
- `src/i18n/` 5 语言资源包（zh-CN / zh-HK / en / ja / ko）
- `capacitor.config.json` M7-C 移动端配置

### Sidecar（`sidecar/`）
- `core/` 11 模块（config / compliance / capability / task_queue / byok / route / local_runtime / project_store / orchestrator / executor / rollout / retry_queue / feature_flags）
- `nodes/` 16 能力节点 + 1 编排器
- `api/` 9 路由模块
- `tests/` 8 测试文件，63 测试

### Server（`server/`）
- `core/` 6 模块（+ M7-B `tenant.py`）
- `api/` 6 路由模块（+ M7-B `tenants.py`）
- `models/` 4 数据模型
- `tests/` 3 测试文件，32 测试（M7-B 24 + M7-C 8）

### 文档
- `V0.1` / `V0.2` / `V0.3` 计划文档
- `docs/architecture.md` 架构图
- `docs/api-contract.md` API 契约
- `docs/db-schema.md` 数据库 schema
- `docs/runbook.md` 运维手册
- `docs/role-consistency.md` 角色一致性
- `docs/alpha-launch.md` Alpha 启动指南
- `docs/mobile.md` **M7-C 移动端** 新文档
- `docs/M0-M5-summary.md` M0-M5 归档
- `docs/M0-M7-summary.md` **本文档** 全链路归档

## Alpha 启动状态

- ✅ V0.3 计划冻结
- ✅ M0-M6 全部交付（16 节点 + 1 编排器）
- ✅ 63/63 + 32/32 = **95/95 自动化测试通过**
- ✅ Alpha dry-run 5/5 通过
- ✅ Alpha 启动 artifacts 完整（监控/反馈/启动指南）
- 🟡 Alpha 自用测试：已生成干跑报告，待真实团队 2 周使用

## Caveats

1. **Sandbox 局限**：sandbox 环境无 GPU / 真实 Key / 团队，自动化覆盖率
3. **M7-A i18n**：新增 3 语言资源包仅覆盖 `local` 模块，其余视图待后续迭代
4. **M7-B SaaS**：注册表是内存实现，生产需替换为 Postgres + Redis
5. **M7-C Mobile**：仅打包配置 + 文档层，原生工程未生成（需 `npx cap add ios/android`）