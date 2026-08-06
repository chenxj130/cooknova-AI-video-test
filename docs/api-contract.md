# API 契约（V0.3 落地版）

> Base URLs：
> - Sidecar：`http://127.0.0.1:7680`（Vite dev 代理 `/api` → Sidecar）
> - 云后端：`http://127.0.0.1:8000`（生产 HTTPS）

---

## A. Sidecar API（本地 FastAPI）

### 项目（M1）
| 方法 | 路径 | 描述 |
|---|---|---|
| POST | `/api/projects` | 新建项目（含全套生成参数） |
| GET | `/api/projects` | 项目列表 |
| GET | `/api/projects/{id}` | 项目详情 |
| PATCH | `/api/projects/{id}` | 更新（部分字段） |
| DELETE | `/api/projects/{id}` | 删除（含产物级联删除） |
| GET | `/api/projects/{id}/bible` | 全书设定 |
| PUT | `/api/projects/{id}/bible` | 保存全书设定 |
| GET | `/api/projects/{id}/artifacts` | 所有步骤产物 |
| GET | `/api/projects/{id}/artifacts/{step}?episode_index=0` | 单步骤产物 |

### 短剧流水线（M1）
| 方法 | 路径 | 描述 |
|---|---|---|
| POST | `/api/pipelines/run` | 整条 8 步流水线（M2：含 characters/scenes/keyframes/prompts） |
| POST | `/api/pipelines/step` | 单步重跑（含级联失效下游产物） |
| GET | `/api/pipelines/{run_id}` | 查询 run 状态与各步状态 |

**M2 关键参数（keyframes 步骤）**：
```json
{
  "node_id": "image_gen",
  "params": {
    "prompt": "...",
    "reference_images": [
      { "role": "character", "character_id": "char_yingzheng", "weight": 0.85 }
    ],
    "consistency_strategy": "ip_adapter_plus",
    "lora_path": "characters/yingzheng.safetensors"
  }
}
```

返回示例（关键帧产物含 `consistency_proof`）：
```json
{
  "images": [{
    "url": "https://...",
    "watermark_applied": true,
    "consistency_proof": {
      "strategy": "ip_adapter_plus",
      "ref_count": 1,
      "model_id": "seedream-5-pro",
      "computed_at": "..."
    }
  }]
}
```

Provider 能力差异（M1.5 §5）：`jimeng` 软参考（描述注入 prompt）/ `kling` 视频角色参考 / `comfyui` 完整 IP-Adapter + LoRA + Reference-only。

### 节点
| 方法 | 路径 | 描述 |
|---|---|---|
| GET | `/api/capabilities` | 返回 `NodeInfo[]` |
| GET | `/api/capabilities/{id}` | 单节点 |
| POST | `/api/capabilities/{id}/estimate` | 入参 `params: dict` → 成本预估 |

### 任务
| 方法 | 路径 | 描述 |
|---|---|---|
| POST | `/api/tasks` | 提交任务；返回 `Task` |
| GET | `/api/tasks/{id}` | 查询任务 |
| GET | `/api/tasks?status=running` | 列表过滤 |
| POST | `/api/tasks/{id}/cancel` | 取消 |
| GET | `/api/tasks/{id}/events` | SSE 进度流 |

`POST /api/tasks` Body：
```json
{
  "node_id": "text_gen",
  "params": { "messages": [{"role":"user","content":"..."}], "max_tokens": 256 },
  "route_mode": "byok",
  "byok_key_ref": "deepseek:xxx",
  "watermark_level": "standard",
  "compliance_token": "jwt...",   // 🔴 必填
  "operator": "local-user",
  "priority": 5,
  "timeout_seconds": 600
}
```

### BYOK Key
| 方法 | 路径 | 描述 |
|---|---|---|
| POST | `/api/auth/byok` | Body `{provider, api_key}` → 返回 `byok_key_ref` |

### 合规
| 方法 | 路径 | 描述 |
|---|---|---|
| GET | `/api/compliance/watermark-policy` | 水印档位策略 |
| GET | `/api/compliance/flags` | 当前远程开关 |
| GET | `/api/compliance/audit/recent` | 本地审计查询 |

### 健康
| 方法 | 路径 |
|---|---|
| GET | `/health` |

---

## B. 云后端 API

### 账户
| 方法 | 路径 | 描述 |
|---|---|---|
| POST | `/api/auth/register` | 注册 |
| POST | `/api/auth/login` | 登录（JWT） |

### 钱包
| 方法 | 路径 | 描述 |
|---|---|---|
| POST | `/api/wallet/topup` | 充值（M0 mock） |
| GET | `/api/wallet/balance` | 余额 |
| GET | `/api/wallet/txns` | 流水 |

### 代理网关
| 方法 | 路径 | 描述 |
|---|---|---|
| POST | `/api/proxy/relay` | Body `{provider, path, payload, api_key}` → Provider 转发 |

### 合规中心
| 方法 | 路径 | 描述 |
|---|---|---|
| POST | `/api/compliance/audit/batch` | Sidecar 上报；`X-Sidecar-Token` 握手 |
| GET | `/api/compliance/flags?version=&region=` | 开关下发 |
| POST | `/api/compliance/token` | 🔴 能力合规令牌签发（JWT） |

### 价格中心
| 方法 | 路径 | 描述 |
|---|---|---|
| GET | `/api/pricing` | `{version, issued_at, items: {node_id: [...]}}` |

---

## C. Sidecar ↔ 云后端握手

- Sidecar → `/api/compliance/audit/batch`：`X-Sidecar-Token: <AI_SERVER_SIDECAR_SHARED_SECRET>`
- Sidecar → `/api/compliance/flags`：同 token，附 `version` 与 `region` 查询参数
- 客户端 → 云后端：`Authorization: Bearer <JWT>`（M0 起即为生产契约）

---

## D. 错误语义
- `403 compliance`：🔴 节点未传令牌
- `409 task not cancellable`：任务不在可取消状态
- `402 wallet insufficient`：余额不足（M1 接入）
- SSE `events` 终止于 `success/failed/canceled` 之一