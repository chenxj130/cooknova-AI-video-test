# Alpha 启动指南（V0.3 R5）

> **启动时间**：2026-08-06
> **目标**：团队 5-10 人内部自用，2 周跑出 V0.3 R5 验收指标

---

## 1. 启动前确认

- [x] 109/109 自动化测试通过（`pytest sidecar/tests/ server/tests/`）
- [x] Alpha dry-run 5/5 通过（`scripts/alpha_dryrun.py`）
- [x] 安全审计 14 项修复完成（`docs/security-audit.md`）
- [x] 真实 DeepSeek Key 已配置（`AI_RELAY_AUTH_TOKEN` 或 BYOK 录入）
- [x] 真实可灵 Kling Key 已配置（若使用视频生成）
- [x] 多平台发布 Key 已录入（`/api/publish-keys`，若使用 publish）
- [x] 团队 5-10 人名单已确定（按 user_id 分桶入灰度）

---

## 2. 启动步骤

### 2.1 启动云后端（docker-compose）
```bash
cd /sandbox/workspace/ai-platform
docker-compose up -d
docker-compose ps   # 等待 postgres/redis/server 健康
```

### 2.2 启动 Sidecar
```bash
cd sidecar
export AI_DATA_DIR=./.ai_platform_alpha
export AI_SQLITE_PATH=./.ai_platform_alpha/sidecar.db
export AI_RELAY_SERVER_URL=https://<your-server>
export AI_RELAY_AUTH_TOKEN=<shared-secret>
python3 main.py   # 127.0.0.1:7680
```

### 2.3 启动客户端（开发模式）
```bash
cd client
npm install
npm run dev   # http://localhost:5173
```

### 2.4 验证启动
```bash
curl http://127.0.0.1:7680/health
curl http://127.0.0.1:8000/health
PYTHONPATH=sidecar:shared/python:server:. python3 scripts/alpha_dryrun.py
```

---

## 3. 每日监控

### 3.1 采集指标（每日运行）
```bash
PYTHONPATH=sidecar:shared/python:server:. \
  python3 scripts/alpha_metrics.py --since 2026-08-07 --until 2026-08-08
```

输出包含 5 项核心指标 + 阈值对照 + 通过/未通过判定。

### 3.2 关键阈值（V0.3 R5）
| 指标 | 阈值 |
|------|------|
| 崩溃率 | < 0.5% |
| 云端任务成功率 | ≥ 95% |
| 本地任务成功率 | ≥ 90% |
| 成本预估偏差 | < 20% |
| 🔴 合规链路绕过次数 | **0** |
| 计费对账差错次数 | **0** |

### 3.3 反馈采集（每日）
- 缺陷：`docs/templates/alpha-feedback.md` 模板填写 → 提交到 `feedback/YYYY-MM-DD-{initials}.md`
- 崩溃：客户端自动 dump 到 `logs/crash-{date}.log`

---

## 4. 团队使用规范

### 4.1 测试用例（每日必跑）
1. **新建项目 → 跑完整 10 步流水线** → 检查产物正确性
2. **触发 image_executor** → 验证关键帧生成
3. **触发 video_executor** → 验证视频片段生成
4. **多平台发布** → 验证抖音/快手/视频号发布成功（mock）
5. **🔴 节点（face_swap / try_on）** → 验证令牌流程

### 4.2 禁止事项
- ❌ 不要修改 Sidecar 数据库结构（除非经架构师审批）
- ❌ 不要在生产路径使用 BYOK 自带他人 API Key
- ❌ 不要禁用合规水印
- ❌ 不要绕过 🔴 节点令牌流程

---

## 5. 退出 Alpha 条件

**2 周后，验收以下指标：**

| 指标 | 阈值 | 实际 | 状态 |
|------|------|------|------|
| 崩溃率 | < 0.5% | ___ | ☐ |
| 云端任务成功率 | ≥ 95% | ___ | ☐ |
| 本地任务成功率 | ≥ 90% | ___ | ☐ |
| 成本预估偏差 | < 20% | ___ | ☐ |
| 🔴 合规绕过 | 0 | ___ | ☐ |
| 计费对账差错 | 0 | ___ | ☐ |

**5 项达标** → 启动 Beta 邀请制（10-20 用户）
**3-4 项达标** → 修复后重测
**< 3 项达标** → 推迟 Beta，回到 M6 修复

---

## 6. 应急联系

- **侧车崩溃 / 任务卡死**：查看 `sidecar/logs/`，重启 Sidecar
- **云后端 5xx**：检查 `docker-compose logs server`
- **🔴 节点异常绕过**：立即查 `audit_log`（云后端）→ 暂停相关 user_id → 上报架构师
- **支付对账异常**：联系云后端运维

---

## 7. 启动后 24h 关注

- 服务稳定性（崩溃次数）
- 关键功能跑通率（10 步流水线 1 集）
- 团队工单密度（≤ 5 单/天）
- 任何 P0/P1 缺陷 → 立即响应

---

## 8. 启动产物

- [x] **监控脚本**：`scripts/alpha_metrics.py`
- [x] **反馈模板**：`docs/templates/alpha-feedback.md`
- [x] **本指南**：`docs/alpha-launch.md`
- [x] **架构归档**：`docs/M0-M5-summary.md`

---

*Alpha dry-run 5/5 通过，团队可立即启动自用测试。*