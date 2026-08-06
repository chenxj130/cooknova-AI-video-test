# 部署 + 真实应用测试指南（保姆级）

> **目标读者**: 第一次接触本项目的开发者 / α 测试团队
> **覆盖范围**: 开发环境 / 生产环境 / 桌面端 / 移动端 / 云后端
> **时间预算**: 完整跑通 1-2 小时；α 团队 5-10 人 2 周

---

## 📋 目录

1. [环境准备](#1-环境准备)
2. [本地开发环境（5 分钟起步）](#2-本地开发环境)
3. [生产云端部署](#3-生产云端部署)
4. [桌面客户端打包](#4-桌面客户端打包)
5. [移动端打包](#5-移动端打包)
6. [真实 α 团队测试全流程](#6-真实-α-团队测试全流程)
7. [生产安全配置清单](#7-生产安全配置清单)
8. [监控与指标采集](#8-监控与指标采集)
9. [故障排查 Runbook](#9-故障排查-runbook)

---

## 1. 环境准备

### 1.1 操作系统

| 平台 | 支持 | 备注 |
|---|---|---|
| macOS 12+ | ✅ 主要开发 | M1/M2/Intel 通用 |
| Windows 10/11 | ✅ | WSL2 推荐用于 Python 工具链 |
| Ubuntu 22.04 LTS | ✅ | 生产推荐 |
| CentOS 7+ | ⚠️ | 需装 Python 3.12 |
| iOS 15+ | ✅ | 真机测试需 Apple Developer |
| Android 11+ | ✅ | 真机测试需 USB 调试 |

### 1.2 必需工具

```bash
# Python 3.12
python3 --version  # 应输出 Python 3.12.x

# Node.js 20 LTS
node --version  # 应输出 v20.x

# npm 10+
npm --version

# Docker 24+（生产环境）
docker --version

# Git 2.40+
git --version
```

### 1.3 硬件推荐

| 角色 | CPU | 内存 | 存储 | GPU |
|---|---|---|---|---|
| 开发机 | 4 核 | 8 GB | 50 GB | 选配 |
| α 团队本地推理 | 8+ 核 | 16+ GB | 100 GB | RTX 3060+ |
| 云后端 | 8 核 | 32 GB | 200 GB SSD | — |
| 数据库 | 4 核 | 16 GB | 500 GB SSD | — |

---

## 2. 本地开发环境

### 2.1 克隆仓库

```bash
git clone https://github.com/chenxj130/ai-platform.git
cd ai-platform

# 如未推送 GitHub，先用 tar 包解压
# tar -xzf ai-platform-v0.3.0-rc1.tar.gz
```

### 2.2 启动云后端（首选 docker-compose）

```bash
# 启动 Postgres + Redis + Server
docker-compose up -d

# 验证
docker-compose ps
# 应看到 postgres / redis / server 都 healthy

# 查看 server 日志
docker-compose logs -f server
```

### 2.3 启动 Sidecar（Python）

```bash
# 创建虚拟环境
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# 装依赖
pip install -r server/requirements.txt
pip install -r sidecar/requirements.txt

# 设置环境变量
export AI_DATA_DIR=./.ai_platform_alpha
export AI_SQLITE_PATH=./.ai_platform_alpha/sidecar.db
export AI_RELAY_SERVER_URL=http://127.0.0.1:8000
export AI_RELAY_AUTH_TOKEN=dev-shared-secret

# 启动
python3 sidecar/main.py
# 监听 127.0.0.1:7680
```

### 2.4 启动客户端（开发模式）

```bash
cd client
npm install
npm run dev
# 打开 http://localhost:5173
```

### 2.5 验证

```bash
# 后端健康
curl http://127.0.0.1:8000/health
# {"status":"ok","version":"0.3.0"}

# Sidecar 健康
curl http://127.0.0.1:7680/health
# {"status":"ok","version":"0.3.0"}

# 跑 5 项 Alpha dry-run
python3 scripts/alpha_dryrun.py
# 应输出 5/5 PASS

# 跑全量测试
PYTHONPATH=. python3 -m pytest sidecar/tests/ server/tests/ scripts/tests/ -q
# 应输出 134 passed
```

---

## 3. 生产云端部署

### 3.1 选云服务商

| 服务商 | 推荐套餐 | 月成本估算 | 备注 |
|---|---|---|---|
| 阿里云 | ECS 8 核 32G + RDS PG + Redis | ¥800-1500 | 国内合规 |
| AWS | EC2 t3.xlarge + RDS + ElastiCache | $200-400 | 全球化 |
| 腾讯云 | CVM 8 核 32G + TencentDB | ¥800-1500 | 国内合规 |
| 自建 IDC | 8 核 32G × 2 + NAS | ¥500-1000 | 需 NAT + 防火墙 |

### 3.2 部署步骤（以阿里云 ECS 为例）

```bash
# 1. SSH 到服务器
ssh root@your-server-ip

# 2. 安装 Docker
curl -fsSL https://get.docker.com | sh
systemctl enable docker && systemctl start docker

# 3. 拉项目
git clone https://github.com/chenxj130/ai-platform.git
cd ai-platform

# 4. 配生产环境变量（关键！）
cat > server/.env <<'EOF'
AI_SERVER_ENVIRONMENT=production
AI_SERVER_SERVER_HOST=0.0.0.0
AI_SERVER_SERVER_PORT=8000
AI_SERVER_DATABASE_URL=postgresql+asyncpg://aiplatform:STRONG_PWD@postgres:5432/aiplatform
AI_SERVER_REDIS_URL=redis://redis:6379/0
AI_SERVER_JWT_SECRET=REPLACE_WITH_32_BYTE_RANDOM_HEX
AI_SERVER_SECRET_KEY=REPLACE_WITH_FERNET_KEY
AI_SERVER_SIDECAR_SHARED_SECRET=REPLACE_WITH_BEARER_TOKEN
AI_SERVER_COMPLIANCE_TOKEN_SECRET=REPLACE_WITH_32_BYTE_RANDOM_HEX
AI_SERVER_CORS_ALLOWED_ORIGINS=["https://your-domain.com"]
EOF

# 5. 生成密钥（生产环境必做）
python3 -c "from cryptography.fernet import Fernet; print('FERNET:', Fernet.generate_key().decode())"
python3 -c "import secrets; print('JWT_SECRET:', secrets.token_hex(32))"
python3 -c "import secrets; print('COMPLIANCE_SECRET:', secrets.token_hex(32))"
python3 -c "import secrets; print('SIDECAR_SECRET:', secrets.token_urlsafe(48))"

# 6. 启动
docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d

# 7. 验证
docker-compose ps
curl -H "Host: your-domain.com" http://127.0.0.1:8000/health
```

### 3.3 HTTPS 配置

```bash
# 用 Caddy（自动 Let's Encrypt）
cat > Caddyfile <<'EOF'
your-domain.com {
    reverse_proxy 127.0.0.1:8000
    encode gzip
}
EOF

# docker-compose 里加 caddy
docker-compose up -d caddy
```

### 3.4 数据库迁移

```bash
# 首次启动会自动建表（Base.metadata.create_all）
# 第二次：手动迁移
docker-compose exec server alembic upgrade head
```

---

## 4. 桌面客户端打包

### 4.1 macOS

```bash
cd client
npm install
npm run build   # 输出到 dist/spa/

# Electron 打包
npm install -g electron-builder
npx electron-builder --mac --x64 --arm64
# 输出：dist/electron/AI Platform-0.3.0.dmg

# 公证（gatekeeper 必需）
# 1. Apple Developer 账号
# 2. 申请 Developer ID Application 证书
# 3. 配置环境变量
export CSC_LINK=/path/to/certificate.p12
export CSC_KEY_PASSWORD=your-password
export APPLE_ID=your@email.com
export APPLE_APP_SPECIFIC_PASSWORD=xxxx-xxxx-xxxx-xxxx
npx electron-builder --mac --x64 --arm64 --publish never
```

### 4.2 Windows

```bash
# 在 Windows 上（或 macOS + Wine）
cd client
npm install
npm run build
npx electron-builder --win --x64

# 输出：dist/electron/AI Platform Setup 0.3.0.exe
```

### 4.3 安装后启动

| 平台 | 路径 |
|---|---|
| macOS | /Applications/AI Platform.app |
| Windows | C:\Program Files\AI Platform\AI Platform.exe |
| Linux | AppImage 直接运行 |

---

## 5. 移动端打包

### 5.1 iOS

```bash
# 前置：Xcode 15+ + Apple Developer 账号
cd client
npm install
npm run build
npx cap add ios
npx cap sync

# 打开 Xcode
npx cap open ios

# 在 Xcode：
# 1. 选 team + bundle id
# 2. Product → Archive
# 3. Distribute App → App Store Connect / Ad Hoc

# 命令行打包
cd ios/App
xcodebuild -workspace AI\ Platform.xcworkspace \
  -scheme "AI Platform" \
  -configuration Release \
  -archivePath build/AIPlatform.xcarchive \
  archive
xcodebuild -exportArchive \
  -archivePath build/AIPlatform.xcarchive \
  -exportPath build/IPA \
  -exportOptionsPlist exportOptions.plist
```

### 5.2 Android

```bash
cd client
npm install
npm run build
npx cap add android
npx cap sync

# 命令行打包
cd android
./gradlew assembleRelease
# 输出：android/app/build/outputs/apk/release/app-release.apk

# AAB（Google Play）
./gradlew bundleRelease
# 输出：android/app/build/outputs/bundle/release/app-release.aab
```

---

## 6. 真实 α 团队测试全流程

### 6.1 启动前检查（每个团队成员）

```bash
# 1. 客户端最小版本
# 桌面 0.3.0-rc1 / 移动 Capacitor 0.3.0-rc1

# 2. 配置 Provider Key
# 客户端 → 设置 → BYOK Key → 录入
#   - DeepSeek: sk-xxx
#   - Kling: xxxx-xxxx-xxxx
#   - 其它按需

# 3. 验证
curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8000/api/wallet/balance
```

### 6.2 每日必做（PM 巡检）

```bash
# 1. 采集昨日指标
python3 scripts/alpha_metrics.py --since 2026-08-07 --until 2026-08-08

# 2. 检查客户端反馈
# 团队成员在 feedback/alpha-YYYY-MM-DD-{initials}.md 提交

# 3. 看 dry-run 仍 OK
python3 scripts/alpha_dryrun.py
```

### 6.3 跑通一个完整短剧（1 个新人首日）

```bash
# 步骤：
# 1. 打开客户端 → 短剧工作台 → 新建项目
# 2. 填项目名"My First Drama"
# 3. 添加分镜（≥ 5 集）
# 4. 触发管线（编排器自动推导 DAG）
# 5. 等待若干分钟（文本 1s / 图 5-10s / 视频 30-60s）
# 6. 检查合成片：客户端 / 短剧工作台 → 完成

# 关键校验：
# ✅ 至少 1 个集成片含完整水印
# ✅ 审计日志已落 SQLite（sidecar/.ai_platform/sidecar.db）
# ✅ 任务成功率 ≥ 95%（本地无 GPU 应 ≥ 90%）
```

### 6.4 触发 🔴 节点（face_swap / try_on）

```bash
# 前置：必须先在客户端"合规中心"申请 🔴 能力码
# 1. 签署测试协议（V0.3 §1.2）
# 2. 获得合规令牌（JWT），30 分钟有效
# 3. 调用 face_swap / try_on 节点

# curl 测试
curl -X POST http://127.0.0.1:7680/nodes/face_swap \
  -H "Content-Type: application/json" \
  -d "{
    \"video_url\": \"<your-test-video.mp4>\",
    \"face_ids\": [\"<reference-face.jpg>\"],
    \"compliance_token\": \"<JWT-token-from-/api/compliance/token>\"
  }"

# 校验：
# ✅ 输出永久含 visible="AI生成·本平台出品" 角标（C-6 加固后）
# ✅ 元数据含 ai_generated: true + GB 45438-2025-compatible
# ✅ 审计日志已写
```

### 6.5 α 结束判定（5 项指标）

| # | 指标 | 阈值 | 采集脚本 |
|---|------|------|----------|
| 1 | 客户端崩溃率 | < 0.5% | `alpha_metrics.py` |
| 2 | 云端任务成功率 | ≥ 95% | 同上 |
| 3 | 成本预估偏差 | < 20% | `alpha_metrics.py --cost` |
| 4 | 🔴 合规链路绕过 | 0 次 | 审计 + dry-run |
| 5 | 资金对账差错 | 0 笔 | `/api/commerce/reconciliation` |

**任一未达 → 回到 α 修复；全达 → 启动 β 邀请制**（详见 [docs/beta-launch.md](beta-launch.md)）。

---

## 7. 生产安全配置清单

> 来源：[docs/security-audit.md](security-audit.md) §9 残余风险 + C-6 全部修复

### 7.1 必设环境变量（生产）

```bash
# 1. 禁用一切 dev 占位
AI_SERVER_ENVIRONMENT=production
AI_SERVER_JWT_SECRET=$RANDOM_64_HEX           # 必设
AI_SERVER_SECRET_KEY=$FERNET_KEY              # 必设
AI_SERVER_SIDECAR_SHARED_SECRET=$RANDOM_64    # 必设
AI_SERVER_COMPLIANCE_TOKEN_SECRET=$RANDOM_64  # C-6 必设

# 2. 强制 HTTPS
AI_SERVER_CORS_ALLOWED_ORIGINS=["https://your-domain.com"]  # 禁通配

# 3. 绑监听
AI_SERVER_SERVER_HOST=0.0.0.0  # 0.0.0.0 + 反向代理（nginx/caddy）
```

### 7.2 启动期检查（fail-fast 已内置）

```bash
# 如果运行时启动失败看到类似信息：
# [config] 生产模式启动失败，以下占位符必须替换：
#  - AI_SERVER_JWT_SECRET 仍是占位符
#  - CORS 允许通配（不允许在生产）
# 就是这 7.1 的环境变量没设，**按字面补齐即可**
```

### 7.3 第三方依赖漏洞巡检

```bash
# 每周一次
pip-audit -r server/requirements.txt  # 0 CVE 必须
bandit -r sidecar/ server/ -f json  # High 必须 0

# 集成到 CI：.github/workflows/ci.yml 已自动跑
```

### 7.4 网络安全

```bash
# 1. 防火墙（仅 80/443 暴露）
ufw allow 80
ufw allow 443
ufw deny 8000     # 后端不直接暴露
ufw deny 7680     # Sidecar 只本地监听

# 2. fail2ban 防爆破
apt install fail2ban
systemctl enable fail2ban

# 3. 数据库限制 source IP
# PG pg_hba.conf: host all all 0.0.0.0/0 md5  → 改为 10.0.0.0/8
```

---

## 8. 监控与指标采集

### 8.1 Prometheus 集成

```python
# server/main.py 加（sandbox 未实现，β 之前 PR）
from prometheus_fastapi_instrumentator import Instrumentator
Instrumentator().instrument(app).expose(app)
```

### 8.2 业务指标

```bash
# 每日 0:00 跑（cron）
0 0 * * * cd /opt/ai-platform && PYTHONPATH=. python3 scripts/alpha_metrics.py --since $(date -d yesterday +%F) --until $(date +%F) | mail -s "AI platform 每日指标" admin@example.com
```

### 8.3 错误监控

```bash
# Sidecar 日志
tail -f /var/log/ai-platform/sidecar.log | grep -i error

# Server 日志
docker-compose logs -f server | grep -i error
```

---

## 9. 故障排查 Runbook

| 现象 | 原因 | 解决 |
|---|---|---|
| 客户端连不上 Sidecar | Sidecar 没启动 / 端口错 | `python3 sidecar/main.py` 验证 7680 端口 |
| 产出没水印 | compliance_token 缺失 | 走 `/api/compliance/token` 申请 |
| 🔴 节点拒绝 | token 过期 / 节点不匹配 | 重新申请合规令牌 |
| Payment 失败 | 余额不足 / mock 渠道未配 | `POST /api/wallet/topup` |
| 数据库连接错 | password 错 / postgres 没起 | `docker-compose ps` + `docker-compose restart postgres` |
| Mob 包 5+ 分钟 | 首次 sync 拉资源 | 等待，第二次起 30-60s |
| Mac M-series 渲染慢 | Apple Silicon 兼容 | sidecar `--backend coreml` 切换，或等 P2 图形驱动 |

更详细问题：[docs/runbook.md](runbook.md)

---

## 10. 上线 Checklist

- [ ] GitHub 仓库已 push（v0.3.0-rc1 tag）
- [ ] 云后端 PostgreSQL + Redis 已建
- [ ] HTTPS 证书已部署（Caddy/Let's Encrypt）
- [ ] 7 个生产环境变量已设
- [ ] 桌面端 DMG/EXE 已签名
- [ ] 移动端 IPA/AAB 已签名（TestFlight / Internal Track）
- [ ] 反馈模板已发给团队（5-10 人）
- [ ] 每日 PM 巡检 cron 已配
- [ ] 备份策略已部署（PG 每日 dump + OSS）
- [ ] 监控告警已配置（飞书/钉钉 webhook）

---

**部署指南完。完整迁移到生产预计 1-2个工作日。**

紧急联系：仓库 Issues / 飞书群 / [假定的运维值班表]
