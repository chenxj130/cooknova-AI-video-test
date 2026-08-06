# AI 多模型内容生成平台

> **当前版本**: v0.3.0-rc1（α 启动就绪）
> **完整归档**: [docs/M0-M8-summary.md](docs/M0-M8-summary.md)
> **部署指南**: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) · **保姆级，新人可照做**
> **安全审计**: [docs/security-audit.md](docs/security-audit.md)
> **GitHub 同步**: [docs/GITHUB_SYNC.md](docs/GITHUB_SYNC.md)

基于 V0.3 计划冻结版启动开发的 monorepo。**16 节点 + 1 编排器**，三端分层（Electron+Vue3 客户端 / FastAPI Sidecar / FastAPI+PostgreSQL+Redis 云后端），C-6 后全部安全加固。

---

## 🏗️ 仓库结构

```
ai-platform/
├── shared/                  # 跨端共享协议（Python pydantic + TypeScript types）
├── sidecar/                 # 本地 Sidecar 服务（FastAPI）
│   ├── core/                # 13 模块（config / compliance / capability / task_queue / byok / ...）
│   ├── nodes/               # 16 能力节点 + 1 编排器
│   ├── api/                 # 9 路由模块
│   └── tests/               # 71 测试（含 8 个安全加固测试）
├── client/                  # 桌面客户端（Electron + Vue3 + Capacitor）
│   ├── electron/            # Electron 主进程
│   ├── src/                 # Vue3 应用（路由 13 / 视图 11 / 组件 4 / 5 语言 i18n）
│   └── capacitor.config.json  # M7-C 移动端打包
├── server/                  # 云后端（FastAPI + PostgreSQL + Redis）
│   ├── core/                # 安全 / 合规 / 多租户 / 配置
│   ├── api/                 # 10 路由模块（auth / wallet / proxy / compliance / pricing / commerce / tenants / beta / ...）
│   ├── models/              # 5 SQLAlchemy 模型
│   ├── tests/               # 57 测试
│   └── Dockerfile
├── scripts/                 # 实用脚本
│   ├── alpha_dryrun.py        # 5 项 Alpha 验收
│   ├── alpha_metrics.py       # 指标采集
│   ├── alpha_dryrun_report.py # 综合干跑报告
│   └── feedback_aggregator.py # M8 反馈聚合
├── docs/                    # 设计文档
│   ├── M0-M8-summary.md       # 全链路归档
│   ├── security-audit.md      # 安全审计报告
│   ├── beta-launch.md         # Beta 启动指南
│   ├── DEPLOYMENT.md          # 保姆级部署
│   ├── GITHUB_SYNC.md         # GitHub 同步指南
│   ├── m8-requirements/       # M8 需求沉淀
│   └── ...
├── .github/workflows/       # CI / Release / Sync
└── docker-compose.yml       # 云后端开发环境
```

---

## 🚀 快速开始（5 分钟）

```bash
# 1. 启动云后端
docker-compose up -d postgres redis server

# 2. 启动本地 Sidecar
cd sidecar && pip install -r requirements.txt && python3 main.py

# 3. 启动客户端
cd client && npm install && npm run dev

# 4. 验证
python3 scripts/alpha_dryrun.py       # 5/5 PASS
PYTHONPATH=. python3 -m pytest sidecar/tests/ server/tests/ scripts/tests/ -q  # 134 passed
```

详见 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) 「保姆级部署 + 真实测试全流程」。

---

## 📊 当前状态（v0.3.0-rc1）

| 维度 | 状态 |
|---|---|
| 里程碑 | M0-M8 + C 治理 + A 治理 + B 治理 全部交付 |
| 测试 | **134/134** ✅ |
| Alpha dry-run | **5/5** ✅ |
| 文档 | 22 文档（架构/契约/Schema/Runbook/30 节安全审计/...） |
| GitHub | 仓库 `chenxj130/ai-platform` 准备就绪，等首次 push |
| 等团队 | α 5-10 人 2 周真实运行产出五项指标 |

---

## 🎯 关键能力

- **16 能力节点** + **1 编排器**（短剧）
- **双通道商业模式**（BYOK + 官方代付）
- **GB 45438-2025 合规**（🔴 节点 JWT 6 维度签名校验 + 三档水印 + 隐式标识永留）
- **多端交付**（Electron 桌面 + Capacitor iOS/Android + SaaS 多租户）
- **多语言**（zh-CN / zh-HK / en / ja / ko）
- **C-6 安全加固**（14 修复：pyjwt 替换 jose / multipart 0.0.31 / starlette 升级 / 资金幂等 + 行锁 / CORS 收紧 / 拼写 bug 修复）

---

## 📚 文档索引

| 文档 | 用途 |
|---|---|
| **部署** | [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) — 保姆级开发/生产/移动全套 |
| **同步** | [docs/GITHUB_SYNC.md](docs/GITHUB_SYNC.md) — 4 套 GitHub 推送方案 |
| **发布** | [docs/RELEASE_NOTES.md](docs/RELEASE_NOTES.md) — v0.3.0-rc1 变更 |
| **α 启动** | [docs/alpha-launch.md](docs/alpha-launch.md) — 团队 5-10 人 2 周 |
| **β 启动** | [docs/beta-launch.md](docs/beta-launch.md) — 邀请制 10-20 人 3 周 |
| **安全** | [docs/security-audit.md](docs/security-audit.md) — 14 修复 + 10 节 |
| **M8 沉淀** | [docs/m8-requirements/M8_REQUIREMENTS.md](docs/m8-requirements/M8_REQUIREMENTS.md) — 按真实反馈立项 |
| **总归档** | [docs/M0-M8-summary.md](docs/M0-M8-summary.md) — 149 项测试 + 完整矩阵 |
| **架构** | [docs/architecture.md](docs/architecture.md) |
| **API 契约** | [docs/api-contract.md](docs/api-contract.md) |
| **DB Schema** | [docs/db-schema.md](docs/db-schema.md) |
| **运行手册** | [docs/runbook.md](docs/runbook.md) |
| **角色一致性** | [docs/role-consistency.md](docs/role-consistency.md) |
| **移动端** | [docs/mobile.md](docs/mobile.md) |

---

## ✅ 8 步把项目跑起来（30-60 分钟）

```bash
# Step 1: 克隆
git clone https://github.com/chenxj130/ai-platform.git
cd ai-platform

# Step 2: 安装依赖
docker-compose pull
pip install -r server/requirements.txt -r sidecar/requirements.txt
cd client && npm install && cd ..

# Step 3: 启动云后端
docker-compose up -d

# Step 4: 启动 Sidecar
AI_DATA_DIR=./.ai_platform_alpha AI_SQLITE_PATH=./.ai_platform_alpha/sidecar.db \
  python3 sidecar/main.py &

# Step 5: 启动客户端
cd client && npm run dev &

# Step 6: 验证
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:7680/health
python3 scripts/alpha_dryrun.py  # 5/5 PASS

# Step 7: 跑测试
PYTHONPATH=. python3 -m pytest sidecar/tests/ server/tests/ scripts/tests/ -q  # 134 passed

# Step 8: 录入 BYOK Key
# 客户端 → 设置 → BYOK Key → 填 DeepSeek / Kling / ...
```

---

## ⚠️ 重要提醒

- **本仓库仍在 α 阶段**：5-10 人 2 周真实运行验证
- **M8 需求沉淀是骨架**：等真实反馈（≥ 30 条 + 5 P1）后才能立项
- **C-6 §9 残余 P1 治理**：face detection 绑定 / refund API / 平台对账脚本需 β 之前完成
- **贡献前必读**：[docs/M0-M8-summary.md](docs/M0-M8-summary.md) + [docs/security-audit.md](docs/security-audit.md)

---

## 🤝 致谢

V0.3 三轮研讨（开发团队 + 业务 + 合规）/ GB 45438-2025 起草工作组 / 即将启动的 α 测试团队。

---

*快照版本 v0.3.0-rc1 · 2026-08-06*
