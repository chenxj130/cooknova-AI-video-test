# AI 多模型内容生成平台

基于 V0.3 计划冻结版启动开发的 monorepo。

## 仓库结构

```
ai-platform/
├── shared/                  # 跨端共享协议（Python pydantic + TypeScript types）
│   ├── python/
│   └── typescript/
├── sidecar/                 # 本地 Sidecar 服务（FastAPI）
│   ├── core/                # 能力节点框架、任务中心、合规骨架
│   ├── nodes/               # TextGen / ImageGen 等能力节点
│   ├── api/                 # HTTP 路由
│   └── tests/               # 单元测试
├── client/                  # 桌面客户端（Electron + Vue3）
│   ├── electron/            # Electron 主进程
│   └── src/                 # Vue3 应用（路由、视图、组件）
├── server/                  # 云后端（FastAPI + PostgreSQL + Redis）
│   ├── core/                # 安全、合规、配置
│   ├── api/                 # 账户/钱包/代理/合规/价格
│   ├── models/              # SQLAlchemy 模型
│   ├── schemas/             # Pydantic 模式
│   └── migrations/          # Alembic
├── docs/                    # 设计文档（架构/契约/Schema/运行手册）
└── docker-compose.yml       # 云后端开发环境
```

## 快速开始

```bash
# 1. 启动云后端
docker-compose up -d postgres redis server

# 2. 启动本地 Sidecar
cd sidecar && pip install -r requirements.txt && python main.py

# 3. 启动客户端
cd client && npm install && npm run dev
```

详见 [docs/runbook.md](./docs/runbook.md)。

## M0 范围

- 仓库骨架 + 公共协议
- 本地 Sidecar：能力节点框架 + 任务中心 + 合规骨架 + TextGen / ImageGen 节点
- 客户端：导航 IA + 任务中心 UI + 能力节点表单 + 合规骨架 UI
- 云后端：账户 + 钱包 + 代理网关 + 合规中心 + 价格中心
- 一条端到端 BYOK 演示链路：DeepSeek V4-Flash 文本生成
- 设计文档四件套

详见 `/sandbox/workspace/AI多模型平台_软件集成方案_V0.3.md`。