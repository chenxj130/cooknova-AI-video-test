# 运行手册（M0）

## 0. 环境要求
- Python 3.12（Sidecar + 云后端）
- Node 20+（客户端）
- Docker + docker-compose（推荐云后端开发环境）
- macOS / Windows / Linux 均可

## 1. 启动云后端（推荐）
```bash
cd /sandbox/workspace/ai-platform
docker-compose up -d postgres redis server
# 等待 healthcheck：
docker-compose ps
```

## 2. 启动云后端（本地直跑）
```bash
cd /sandbox/workspace/ai-platform/server
pip install -r requirements.txt
export AI_SERVER_DATABASE_URL=postgresql+asyncpg://aiplatform:aiplatform_dev@127.0.0.1:5432/aiplatform
export AI_SERVER_REDIS_URL=redis://127.0.0.1:6379/0
python main.py  # 0.0.0.0:8000
```

## 3. 启动 Sidecar
```bash
cd /sandbox/workspace/ai-platform/sidecar
pip install -r requirements.txt
# 可选环境变量
export AI_DATA_DIR=./.ai_platform
export AI_SQLITE_PATH=./.ai_platform/sidecar.db
export AI_RELAY_SERVER_URL=http://127.0.0.1:8000
export AI_RELAY_AUTH_TOKEN=dev-shared-secret
python main.py  # 127.0.0.1:7680
```

## 4. 启动客户端（开发模式：仅浏览器/Vite）
```bash
cd /sandbox/workspace/ai-platform/client
npm install
npm run dev    # http://localhost:5173
```

## 5. 启动客户端（完整 Electron）
```bash
cd /sandbox/workspace/ai-platform/client
npm install
npm run build:electron    # 编译 electron/main.ts → dist-electron/
npm run dev:electron     # 启动 Electron，自动 spawn Sidecar
```

## 6. BYOK 端到端演示（手动）
```bash
# 1) 录入 DeepSeek Key（mock，生产应走 IPC + OS 钥匙串）
curl -X POST http://127.0.0.1:7680/api/auth/byok \
  -H "Content-Type: application/json" \
  -d '{"provider":"deepseek","api_key":"sk-YOUR_KEY"}'
# 返回 {"byok_key_ref":"deepseek:<uuid>"}

# 2) 提交任务
curl -X POST http://127.0.0.1:7680/api/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "node_id":"text_gen",
    "params":{"prompt":"写一句关于春天的诗","max_tokens":64},
    "route_mode":"byok",
    "byok_key_ref":"deepseek:<uuid>",
    "watermark_level":"standard"
  }'

# 3) 轮询任务
curl http://127.0.0.1:7680/api/tasks/<task_id>
# status=success 时，result.text 含【AI生成·本平台出品】，result.implicit_metadata 含 GB 45438-2025 标识
```

## 7. 测试
```bash
cd /sandbox/workspace/ai-platform
pip install -e ./sidecar  # 让 sidecar 可被 import（实际只需 PYTHONPATH=.）
pytest sidecar/tests/ -v
# 期望：M2 起 15/15 通过（M0 8 + M1 3 + M2 4）
```

## 8. 关键路径
- 端到端演示 BYOK 链路：`sidecar/tests/test_text_gen_byok.py::test_byok_text_gen_end_to_end`
- 合规骨架单测：`sidecar/tests/test_compliance.py`
- 合规骨架核心代码：`sidecar/core/compliance.py`

## 9. 故障排查
| 现象 | 排查 |
|---|---|
| Sidecar 启动报 "sidecar auth required" | 检查 `AI_RELAY_SERVER_URL` 与云后端 `SIDECAR_SHARED_SECRET` 一致 |
| 任务一直 pending | 检查 Sidecar lifespan 日志中 worker 启动情况；`AC_DATA_DIR` 是否可写 |
| 任务 failed "BYOK 通道必须提供 byok_key_ref" | 检查 POST body 含 byok_key_ref；旧数据库若缺列请删 db 文件 |
| flags 同步失败 | 网络不可达云后端；本地缓存仍生效，默认放行 |
| macOS 无 CUDA | 本地推理能力自动降级；AI 能力路由云端（V0.3 §4.2） |

## 10. M0 → M1 → M2 切换清单

### M1（已完成）
- 项目管理 + 全书设定
- 4 步流水线：outline → mainline → novel → storyboard
- 单步重跑 + 下游级联失效
- YAML 模板引擎 + JSON 解析（宽容围栏）
- 客户端短剧工作台：项目列表 / 新建 / 流水线 / 产物浏览

### M1.5（已完成：研究决策稿）
- 角色一致性三方案对比文档（`docs/role-consistency.md`）
- 选型：**IP-Adapter 主 + 主角 LoRA 补丁 + Reference-only 场景**
- M2 接口预留：`reference_images` / `consistency_strategy` / `lora_path` 入参

### M2（已完成：链路骨架 + 接口预留）
- 流水线扩到 8 步：+ characters / scenes / keyframes / prompts
- ImageGen reference_images 透传 + 跨 Provider 降级（jimeng/kling/comfyui）
- 关键帧 consistency_proof 元数据
- ⚠️ M2 关键帧仅产出 ImageGen 调用参数列表；**真正的图生图自动化调用放 M3**

### M3（已完成：图生图 + 视频生成自动化）
- 10 步完整流水线：+ props / output
- **image_executor**：基于 keyframes 步产物自动调 ImageGen 节点 → 关键帧图片产物入库
- **video_executor**：基于 prompts 步产物自动调 VideoGen 节点 → 视频片段产物入库（首帧图自动绑定）
- **VideoGen 节点（可灵 Kling 3.0）**：std/pro/4k 三档，提交+轮询异步任务
- 客户端 10 步标签页 + 关键帧网格预览 + 视频 HTML5 播放器

### M4（已完成：本地运行时 + 🔴 能力节点）
- **本地运行时**（`/api/local/probe`）：OS / GPU / CUDA / MPS / ffmpeg 探测 + 能力矩阵推导
- **MediaKit 节点**：FFmpeg 封装（音频提取 / 切片 / 转码）
- **AutoCut 节点**：FFmpeg concat demuxer 智能混剪
- **🔴 FaceSwap 节点**：完整合规链路（令牌守卫 + 永久显式水印 + auth_record_id + remote_flag）
- **🔴 TryOn 节点**：同上，虚拟换装场景
- **客户端**：本地工具页面 + 🔴 协议签署 + 令牌申请 + 调用 UI
- 10 个 M4 测试覆盖：本地探测 / 技能矩阵 / 🔴 合规链路 / API 403 / ffmpeg 兜底

### M5（下一步）
- 多平台发布（抖音/快手/视频号 真实 API 对接）
- 真实本地 ComfyUI IP-Adapter 协议接入
- 真实 FaceFusion / IDM-VTON 本地引擎接入
- 商业化：会员、充值、发票、对账
- 双端商店版打包 + 公证（Win 代码签名 / macOS notarization）