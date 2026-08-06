# AI 多模型平台 · 架构总览（V0.3 落地版）

## 1. 三端分层

```
┌─────────────────────────────────────────────────────────────┐
│ L1 客户端（Electron + Vue3 + Element Plus）                    │
│   ├─ 导航 IA（18 项；28 → 18 重叠归零）                       │
│   ├─ 能力节点表单 + 任务中心 UI + 合规骨架 UI                 │
│   └─ BYOK Key 录入（OS 钥匙串 / safeStorage）                │
└─────────────────────────────────────────────────────────────┘
                │ IPC + HTTP/127.0.0.1:7680
┌─────────────────────────────────────────────────────────────┐
│ L2 本地 Sidecar（FastAPI · Python）                          │
│   ├─ 能力节点框架（TextGen / ImageGen / 13 个待接入）          │
│   ├─ 任务中心（asyncio 双通道队列 + SQLite 持久化）            │
│   ├─ 合规骨架（审计 + 水印 + 开关 + 令牌守卫）                 │
│   └─ 算力路由（BYOK / RELAY）                                 │
└─────────────────────────────────────────────────────────────┘
                │ HTTPS / Provider 直连或云后端代付
┌─────────────────────────────────────────────────────────────┐
│ L3 云后端（FastAPI · Python · PostgreSQL · Redis）            │
│   ├─ 账户 + 钱包 + 充值 + 对账                                │
│   ├─ 代理网关（Provider Key 托管）                            │
│   ├─ 合规中心（审计聚合 / 开关下发 / 令牌签发）                │
│   └─ 价格中心（热下发）                                       │
└─────────────────────────────────────────────────────────────┘
```

## 2. 能力中台：15 节点 + 1 编排器（V0.2 §2.1 定稿）

| # | 节点 | 合规 | M0 状态 | M2-M4 计划 |
|---|------|------|---------|-------------|
| 1 | 文本生成 TextGen | 🟢 | ✅ 已实现（DeepSeek V4-Flash） | M3 增加模板化（话术） |
| 2 | 图片生成 ImageGen | 🟢 | ✅ 已实现（Seedream 5） | M3 增 Inpainting/放大 |
| 3 | 视频生成 VideoGen | 🟢 | ⏳ | M2 接入可灵/即梦 |
| 4 | 音乐生成 MusicGen | 🟢 | ⏳ | M3 接入 Suno |
| 5 | 语音合成 TTS | 🟢 | ⏳ | M3 接入 edge-tts/SoVITS |
| 6 | 视觉理解 Vision2Text | 🟢 | ⏳ | M3 接入 JoyCaption |
| 7 | 图像增强 Enhance | 🟢 | ⏳ | M3 接入 Real-ESRGAN |
| 8 | 视频净化 Cleanse | 🟡 | ⏳ | M3 实现（去水印×3 合并） |
| 9 | 动作迁移 MotionTransfer | 🟡 | ⏳ | M4 |
| 10 | 人物替换 FaceSwap | 🔴 | ⏳ | M4（含令牌+水印） |
| 11 | 虚拟换装 TryOn | 🔴 | ⏳ | M4（含令牌+水印） |
| 12 | 数字人 DigitalHuman | 🟡 | ⏳ | M4 |
| 13 | 唇形同步 LipSync | 🟡 | ⏳ | M4 |
| 14 | 媒体工具 MediaKit | 🟢 | ⏳ | M4（FFmpeg 封装） |
| 15 | 智能混剪 AutoCut | 🟢 | ⏳ | M4 |
| 🎬 | 短剧视频编排器 | 🟢 | ⏳ | **M1 主战场** |

## 3. 合规骨架（V0.3 §1，Q5 优先）

### 三道防线
- **事前**：🔴 节点必须 `compliance_token`；人脸/换装前置授权流程
- **事中**：审计写入 + 水印管线强制插入；远程开关闸门
- **事后**：可见水印 + 隐式元数据（C2PA-like）永留；对象信息日志 ≥6 个月

### 三档输出
| 档位 | 显式标识 | 隐式标识 | 适用 |
|---|---|---|---|
| 免费·standard | 标准 | ✅ | 全能力 |
| 付费·light | 弱化 | ✅ | 🟢🟡 |
| 付费·clean | 无（第九条通道） | ✅ | 🟢🟡（🔴 永远禁用） |

### Sidecar 实现位置
- `sidecar/core/compliance.py`：`AuditLog`（本地 SQLite + 上报）、`FeatureFlagsStore`（心跳同步）、`WatermarkPipeline`（三档应用）、`ComplianceTokenGuard`（🔴 守卫）
- `sidecar/api/compliance.py`：策略查询 / 审计查询 / 开关下发
- `sidecar/main.py` lifespan：注册节点 → 审计 init → 开关拉取 → 任务中心启动 → 60s 周期上报/清理

## 4. 商业模式（V0.3 §3）

```
能力节点 ──┬─ BYOK：用户 Key 入 OS 钥匙串 → Sidecar 直接 HTTP Provider
           └─ RELAY：客户端 → 云代理网关（Provider Key 托管 KMS） → Provider
                       → 扣算力点 + 全审计
```

🔴 能力：BYOK 默认关闭（V0.3 R1）；用户签署协议 → 个人中心开通 → 代付通道 + 令牌申请

## 5. 双端适配（V0.3 §4.2）

| 环境 | 本地推理 | 策略 |
|---|---|---|
| Win + N 卡 | 全功能 | 用户可选 |
| Win 无独显 | CPU 工具 | AI 路由云端 |
| macOS Apple Silicon | ComfyUI 走 MPS | 多数自动云端 |
| macOS Intel | 不可用 | 全云端 |

能力探测矩阵在 Sidecar 启动时构建，驱动 UI 动态启停。

## 6. 目录索引
- 仓库根：`/sandbox/workspace/ai-platform/`
- 计划文档：`/sandbox/workspace/AI多模型平台_软件集成方案_V0.3.md`
- API 契约：`docs/api-contract.md`
- DB Schema：`docs/db-schema.md`
- 运行手册：`docs/runbook.md`

## 7. M0 + M1 + M1.5 + M2 + M3 + M4 验证记录

| 项 | 状态 |
|---|---|
| M0：8/8 单元 + 集成测试通过 | ✅ |
| M0：BYOK 端到端（DeepSeek 文本生成） | ✅ |
| M0：合规骨架（🔴 / 水印 / 审计 / 开关） | ✅ |
| M1：4 步短剧流水线 + 单步重跑 + 级联失效 | ✅ |
| M1.5：角色一致性三方案选型文档 | ✅ |
| M2：8 步流水线 + ImageGen reference 透传 + consistency_proof | ✅ |
| M3：10 步完整流水线 + image_executor + video_executor + VideoGen 节点 | ✅ |
| **M4：本地运行时探测 + MediaKit (FFmpeg) + AutoCut + 🔴 FaceSwap/TryOn** | ✅ |
| M4：🔴 节点完整合规链路（令牌 + 永久水印 + 审计） | ✅ |
| **总计：29/29 测试通过（M0+M1+M2+M3+M4 累计）** | ✅ |