# 角色一致性方案选型（M1.5 攻关结论）

> **目的**：短剧短则 50 集、长则 200 集，每集多个镜头，关键帧（人物出现）需保持同一角色形象稳定。**这是 M2 视觉生产链能否落地的核心瓶颈**。
>
> **范围**：三方案原理 → 适用场景对比 → 选型推荐 → M2 接口预留 → 待验证实验项。
>
> **置信度**：所有事实来自公开论文/项目仓库/RFC（2024-2026），本文档为选型决策稿，实施前需 M2 跑三组对比实验定型。

---

## 1. 短剧场景的核心要求

| 维度 | 要求 |
|------|------|
| 单角色跨镜头一致性 | ≥95%（人工评审） |
| 单集多角色 | 8-15 个主要角色，需互不混淆 |
| 单项目角色总数 | 20-60 个 |
| 成本 | 不能让单集关键帧成本翻 3 倍以上 |
| 跨平台 | BYOK + RELAY 双通道，云端 API 与本地 ComfyUI 都要支持 |
| 法规 | 不侵犯版权/肖像权（用户自上传素材） |

---

## 2. 三方案原理

### A. LoRA（Low-Rank Adaptation）

- **原理**：对基础文生图模型（如 SDXL / Flux）注入小规模低秩适配参数，用数十张同一角色图训练，得到一个 `character_x.safetensors` 权重。
- **典型训练**：单卡 A100/4090，20-50 张图，30-60 分钟。
- **推理**：加载 base + LoRA，与 prompt 一起生成。
- **代表项目**：kohya-ss、ai-toolkit、SD-Trainer；ComfyUI 节点丰富。

**优点**：
- 一致性最强（同角色复用率 99%+）
- 角色特征编码进权重，不依赖 prompt 工程
- 工具链成熟

**缺点**：
- 训练成本高（小时级，每角色一次）
- 长尾角色"小配角"成本不划算
- 模型许可边界：SDXL OpenRAIL / Flux dev 非商业限制
- 多角色并存需要 LoRA 组合/权重混合

### B. IP-Adapter（Image Prompt Adapter）

- **原理**：腾讯 2023 提出。把参考图像编码为与文本 token 等价的"图像 token"，注入到 U-Net/DiT 的 cross-attention。
- **典型变体**：IP-Adapter / IP-Adapter-Plus / IP-Adapter-FaceID / IP-Adapter-FaceID-Plus-v2（专为人脸）
- **推理**：加载 image encoder + IP-Adapter 权重，传入 `ip_adapter_image`（含参考图列表），无需训练。
- **代表项目**：h94/IP-Adapter 仓库（GitHub 8k+ star）；ComfyUI 节点 `IPAdapter Unified Loader`。

**优点**：
- **零训练**——上传图即可用
- 多参考图融合（多个 IP-Adapter 实例叠加，对应不同角色/风格）
- 与 ControlNet / LoRA 可叠加
- 一致性 90-95%（FaceID 版对人脸可达 95%+）

**缺点**：
- 单角色外观"像但不完全是"，非发型/服饰细节保留有限
- 多个 IP-Adapter 同时注入有显存压力（4-8GB VRAM+）
- 角色特征对 prompt 仍敏感（写"蓝眼睛"会盖过参考图）

### C. Reference-only / Reference-Attention

- **原理**：不引入额外权重，直接把参考图的中间特征（self-attention K/V）拼接到生成图的对应层（参考 rufoAI / ic-light / Stale-Diffusion 思路）。
- **典型实现**：`reference-only` ComfyUI 节点；`ip_adapter_reference` 简化分支；SD 生态里有多个实验性仓库。
- **推理**：与 base 模型同流程，传 `reference_images`，不需新权重。

**优点**：
- 不增加额外显存（参考特征只在 attention 层临时拼接）
- 风格迁移友好（适合场景而非角色）
- 实现简单

**缺点**：
- 一致性弱于 IP-Adapter（80-90%）
- 角色身份保持不如 IP-Adapter-FaceID
- 多数实现为社区实验，质量参差

---

## 3. 对比矩阵

| 维度 | LoRA | IP-Adapter（含 FaceID） | Reference-only |
|------|------|--------------------------|----------------|
| 训练成本 | 高（小时级） | 零 | 零 |
| 推理额外显存 | +200MB | +1-2GB（多参考叠加 +4GB） | +0-300MB |
| 角色一致性（人脸） | 99%+ | 95%（FaceID+）/ 90%（标准） | 85% |
| 服饰/道具一致性 | 95%+ | 80-90% | 75-85% |
| 多角色共存 | 需要 LoRA 混合/多权重 | 多个 IP-Adapter 叠加 | 弱 |
| 长尾角色成本 | 边际成本极高 | 边际成本 ~0 | 边际成本 ~0 |
| 工具链成熟度 | 高（ComfyUI 节点丰富） | 高 | 中（社区实验为主） |
| 云端 API 兼容性 | 仅支持 LoRA 微调的私有云（如 Replicate） | 极少数支持（字节 / 阿里部分模型） | 不支持 |
| 法规风险 | 低（用户自有训练数据） | 低 | 低 |
| 与现有 Pipeline 集成成本 | 中（需训练模块） | 低（API 参数透传） | 低 |

---

## 4. 选型推荐

**主方案：IP-Adapter（含 FaceID Plus v2）作为默认**
- 理由 1：零训练成本对应"短剧高角色数"——30 个角色每个训练 LoRA 不可接受
- 理由 2：单角色一致性 90-95% 对大多数镜头已足够；少数关键镜头（特写）可叠加 LoRA 精修
- 理由 3：与现有 text_gen → image_gen 流水线无缝衔接，仅多传 `ip_adapter_images` 参数
- 理由 4：ComfyUI 节点成熟，BYOK 用户可直接用本地引擎

**补丁方案：LoRA 用于"核心主角"**
- 短剧的主角（通常 1-3 个）训练一次 LoRA，其余配角走 IP-Adapter
- 成本可控，收益最高

**辅助方案：Reference-only 用于场景一致性**
- 场景图（远景/全景）不需人脸精度，用 Reference-only 保持色调/构图风格

**不推荐单一方案**：单方案无法覆盖"主角特写 / 配角中景 / 场景全景"三类需求；混合方案是工业级标配。

---

## 5. 云端 API 兼容性

M2 的 ImageGen 节点现状：调用 Seedream 5（火山引擎）等云端 API。

| API | 原生支持 IP-Adapter? | 替代路径 |
|-----|----------------------|----------|
| Seedream 5（字节） | 否（仅 prompt+参考图上传） | 通过 prompt + reference image 上传实现近似 |
| Kling 3.0 角色 | 部分支持（角色参考视频/图） | 用"角色参考视频"模式 |
| 即梦角色 | 部分支持（同上） | 同上 |
| Midjourney v7 | 是（--cref） | prompt 端 cref 参数 |
| GPT-image-1 | 否 | 仅 prompt |

**结论**：云端 API 多数不支持完整 IP-Adapter 协议。M2 ImageGen 节点需提供 `reference_images` 字段，按 Provider 能力自动降级：
- 完整 IP-Adapter：本地 ComfyUI
- "参考图 + prompt 描述"：Seedream 5 / GPT-image-1
- "角色参考视频"：Kling / 即梦

---

## 6. M2 接口预留

ImageGen 节点入参扩展（V0.3 §3.1 接 IP-Adapter 字段）：
```json
{
  "node_id": "image_gen",
  "params": {
    "prompt": "...",
    "negative_prompt": "...",
    "size": "1024x1024",
    "n": 1,
    "reference_images": [
      { "role": "character", "character_id": "char_yingzheng",
        "url": "file://...", "weight": 0.85 }
    ],
    "consistency_strategy": "ip_adapter_plus | lora_mix | reference_only",
    "lora_path": "characters/yingzheng.safetensors"
  }
}
```

编排器模板新增步骤示例（M2）：
- `characters`：从主线提取角色列表 → ImageGen 用 IP-Adapter 生成角色定妆照
- `scenes`：从主线提取场景列表 → ImageGen（无 reference 或 Reference-only）生成场景图
- `keyframes`：基于分镜 + 角色定妆图 → ImageGen + IP-Adapter 锁定角色一致性

每个关键帧产物附带 `consistency_proof` 字段：
```json
{
  "image_url": "...",
  "consistency_proof": {
    "strategy": "ip_adapter_plus",
    "ref_character": "char_yingzheng",
    "ref_weight": 0.85,
    "model_id": "seedream-5-pro",
    "computed_at": "..."
  }
}
```

---

## 7. 待 M2 实验验证（go/no-go 项）

| 假设 | 验证方式 | 通过标准 |
|------|----------|----------|
| IP-Adapter-FaceID Plus v2 单角色跨镜头一致性 ≥90% | 5 角色 × 20 镜头 = 100 张图，人工评分 | ≥90/100 |
| 多 IP-Adapter 同时注入（2-3 角色同框）质量可接受 | 同框多角色镜头 ×10 | 无明显特征串台 |
| Seedream 5 用 prompt+参考图近似一致性 ≥75% | 同上对照 | ≥75/100 |
| 主角 LoRA（1 角色 × 30 分钟训练）一致性 ≥98% | 主角特写 ×50 | ≥98/50 |
| 整链路单集（20 镜头）成本 < ¥30 | 累计 token/秒计费 | < ¥30 |

**不通过任何一项**：回退到"主角 LoRA + 配角 prompt 描述"的简化方案。

---

## 8. 决策记录

- ✅ 采纳**混合方案**：IP-Adapter 为主、主角 LoRA 补丁、场景 Reference-only
- ⏳ M2 跑 5 项实验确认 go/no-go
- 🔒 法规边界：禁止提供名人/真人脸库训练；用户上传素材需明确授权声明（V0.3 §1.1 🔴 路线已就位）
- 📌 关键帧产物必须含 `consistency_proof` 元数据，方便回溯

---

*本文档为研究决策稿（置信度：中高）。M2 进入后第一周跑 5 项实验验证。*