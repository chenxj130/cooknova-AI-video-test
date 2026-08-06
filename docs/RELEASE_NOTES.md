# v0.3.0-rc1 发布说明

**发布日期**: 2026-08-06
**仓库**: https://github.com/chenxj130/ai-platform
**Tag**: v0.3.0-rc1
**上游计划**: [V0.3 R5 灰度可靠性测试方案](https://github.com/chenxj130/ai-platform/blob/main/docs/M0-M8-summary.md)

---

## 🎯 这一版本是什么

V0.3 三轮研讨（V0.1 → V0.2 → V0.3）冻结后，**完整跑通 M0-M8 八个里程碑 + C/A/B 三个治理阶段**的胶囊快照。
可直接进入 α 团队 5-10 人 2 周自用测试；β 邀请制骨架就绪。

---

## ✨ 关键能力

### 16 个 AI 能力节点 + 1 编排器

| 类别 | 节点 | 等级 |
|---|---|---|
| 文本 | `text_gen` | 🟡 |
| 图像 | `image_gen` | 🟡 |
| 视频 | `video_gen` | 🟡 |
| 音乐 | `music_gen` | 🟡 |
| 语音 | `tts` | 🟡 |
| 视觉 | `vision2text` | 🟡 |
| 增强 | `enhance` | 🟡 |
| 清理 | `cleanse` | 🟡 |
| 动效 | `motion_transfer` | 🟡 |
| 换脸 | **`face_swap`** | **🔴** |
| 换装 | **`try_on`** | **🔴** |
| 数字人 | `digital_human` | 🟡 |
| 对口 | `lip_sync` | 🟡 |
| 套装 | `media_kit` | 🟡 |
| 剪辑 | `auto_cut` | 🟡 |
| 发布 | `publish` | 🟡 |
| 编排 | `short_drama_orchestrator` | (15 节点之上) |

### 双通道商业模式
- **BYOK** (自带 Provider Key) — 用户主 key，本地存储 Fernet 加密
- **官方代付** — 钱包/会员/发票（mock），`is_mock=True` 防误用
- 算力点 1 元 = 100 点；月度预算 + 单日配额双重限制

### 法规合规（GB 45438-2025）
- 🔴 节点：**任何档位永久显式水印 + 拒绝 clean 档 + JWT 6 维度签名校验**（C-6 加固）
- 三档水印：standard / light / clean
- 隐式标识永留（task_id / node_id / provider / GB 45438-2025-compatible）
- 第九条豁免仅 🟢🟡 适用

### 多端交付
- **桌面**: Electron + Vue 3 + Vite（Win + Mac）
- **移动**: Capacitor（iOS + Android）
- **云端**: FastAPI + PostgreSQL + Redis（多租户 SaaS 化）
- **多语言**: zh-CN / zh-HK / en / ja / ko

---

## 🔒 安全审计（C 阶段）

**14 项修复**（详见 [docs/security-audit.md](docs/security-audit.md)）：

| 类别 | 摘要 |
|---|---|
| 依赖 CVE | python-jose 5×PYSEC + multipart 5×PYSEC + starlette 7×PYSEC + ecdsa 1325 → 全部升级/替换 |
| §10 合规 | 🔴 节点 token 从"结构校验"升级为完整 JWT 签名 + 6 维度校验 |
| 资金 P0 | `commerce.py:83` `userRId` 拼写错误（subscribe 路由自 M5 提交以来从未真正工作） |
| 资金加固 | topup/subscribe 加幂等键 + 行锁 + 单笔上限 10w |
| 配置 | dev/prod 分离 + CORS 收紧 + 占位密钥 fail-fast |
| 隐藏 bug | server/main.py 漏 commerce/tenants import + tenants.py import path 错误 |

---

## 📨 Beta 邀请制（A 阶段）

5 个 API + 19 项测试 + 完整启动指南：

```
POST   /api/beta/invites            邀请码生成（密码学安全 16 字符 base32）
GET    /api/beta/invites            列出我创建的码
DELETE /api/beta/invites/{code}     撤销
POST   /api/beta/redeem            用户兑换（行锁防并发）
GET    /api/beta/eligibility       α 五项指标当前通过
POST   /api/beta/feedback          反馈提交
GET    /api/beta/feedback          反馈列表（按 status/severity 过滤）
```

详见 [docs/beta-launch.md](docs/beta-launch.md)。

---

## 🧪 测试矩阵

| 类别 | 数量 |
|---|---:|
| Sidecar 自动化 | 71（含 8 个安全加固测试） |
| Server 自动化 | 32 + 19 invite + 6 wallet = 57 |
| Scripts 反馈聚合 | 6 |
| **总计** | **134/134 ✅** |
| Alpha dry-run | **5/5 ✅** |
| Alpha 干跑报告 | 71 passed + 5/5 + ready_for_alpha_team=true |

---

## 📦 安装与部署

```bash
# 云后端
cd server && pip install -r requirements.txt && python3 main.py   # 0.0.0.0:8000

# Sidecar
cd sidecar && pip install -r requirements.txt && python3 main.py   # 127.0.0.1:7680

# 客户端（开发）
cd client && npm install && npm run dev   # http://localhost:5173

# 移动端
cd client && npx cap add ios && npx cap add android && npx cap sync
```

详见 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) 完整保姆级指南。

---

## 🛣️ 路线图

| 阶段 | 状态 | 目标 |
|---|---|---|
| **v0.3.0-rc1** | ✅ 当前 | M0-M8 + C+A+B 全部交付 |
| v0.3.0 正式 | 等待 | α 5 项指标达标 |
| v0.4.0-beta | 等待 | β 邀请制 10-20 人 3 周压测 |
| v0.5.0-灰度 | 等待 | 100-200 人灰度 4 周 |
| v1.0.0 正式 | 等待 | 资金链路零事故 |

---

## ⚠️ 已知限制

- **M8 需求沉淀是骨架**（[docs/m8-requirements/](docs/m8-requirements/)）—— 等待真实 α/β 反馈（≥ 30 条 + 5 P1）后才能立项
- **C-6 §9 残余 P1 治理**（face detection 绑定 / refund API / 平台对账脚本）需在 β 之前完成
- **packaging 体积**：Electron 客户端约 120 MB；移动端首次 Capacitor sync 约 5 分钟

---

## 📋 完整 CHANGELOG

### M0-M5.5 (基础交付)
- Sidecar 骨架（任务中心 / 能力节点 / 合规）
- 项目存储 + 管线编排
- Provider 适配 + 能力市场
- 多平台发布 + 真实引擎 + 商业化
- 8 项 known issues 修复

### M6 (8 个新节点)
- vision2text / enhance / cleanse / motion_transfer / digital_human / lip_sync / media_kit / auto_cut

### M7 (移动端 + SaaS + 多语言)
- 5 语言 i18n（zh-CN / zh-HK / en / ja / ko）
- 多租户 SaaS（Tenant / 预算 / 配额 / 4 角色）
- Capacitor 移动端打包配置

### C (安全审计)
- 14 修复 + 19 测试 + 10 节报告

### A (Beta 邀请制)
- 5 路由 + 19 测试 + 启动指南

### B (M8 需求沉淀)
- 骨架 + feedback aggregator + 6 测试

---

## 🙏 致谢

- V0.3 三轮研讨（开发团队 + 业务 + 合规）
- α 测试团队（待启动）
- GB 45438-2025 起草工作组

---

*发布版本 v0.3.0-rc1 · 2026-08-06*
