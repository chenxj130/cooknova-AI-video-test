# Sidecar

本地 FastAPI 服务（M0 范围）。

## 启动
```bash
cd sidecar
pip install -r requirements.txt
python main.py
# 默认监听 127.0.0.1:7680
```

## 能力节点（M0 实现 2 个）
- `text_gen`（DeepSeek V4-Flash，BYOK + RELAY）
- `image_gen`（Seedream 5，BYOK + RELAY）

## 端点（与 docs/api-contract.md 对齐）
- `GET  /api/capabilities` — 节点列表
- `POST /api/capabilities/{id}/estimate` — 成本预估
- `POST /api/tasks` — 提交任务
- `GET  /api/tasks/{id}` — 查询任务
- `POST /api/tasks/{id}/cancel` — 取消
- `GET  /api/tasks/{id}/events` — SSE 进度流
- `POST /api/auth/byok` — 录入 BYOK Key（返回 ref）
- `GET  /api/compliance/watermark-policy` — 水印档位策略
- `GET  /api/compliance/flags` — 当前远程开关
- `GET  /api/compliance/audit/recent` — 本地审计查询

## 测试
```bash
pytest -q
```