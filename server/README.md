# Server

云后端（FastAPI + PostgreSQL + Redis）。

## 启动（推荐 docker-compose）
```bash
docker-compose up -d postgres redis server
```

## 启动（本地）
```bash
pip install -r requirements.txt
export AI_SERVER_DATABASE_URL=postgresql+asyncpg://aiplatform:aiplatform_dev@127.0.0.1:5432/aiplatform
export AI_SERVER_REDIS_URL=redis://127.0.0.1:6379/0
python main.py
```

## 端点（M0）
- `POST /api/auth/register|login` — 账户
- `POST /api/wallet/topup` `GET /api/wallet/balance|txns` — 钱包
- `POST /api/proxy/relay` — 代付通道（受白名单限制）
- `POST /api/compliance/audit/batch` — Sidecar 上报（X-Sidecar-Token 校验）
- `GET  /api/compliance/flags` — 开关下发
- `POST /api/compliance/token` — 🔴 能力合规令牌签发
- `GET  /api/pricing` — 价格中心热下发

详见 [docs/api-contract.md](../docs/api-contract.md)。