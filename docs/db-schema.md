# DB Schema（V0.3 落地版）

## A. Sidecar 本地 SQLite

### project（M1）
| 列 | 类型 | 索引 | 用途 |
|---|---|---|---|
| id | TEXT PK | | |
| title | TEXT | | 项目名 |
| content_scheme | TEXT | | 内容方案（"AI短剧" 等） |
| target_episodes | INTEGER | | 目标集数 |
| aspect_ratio | TEXT | | 画面比例 |
| language | TEXT | | |
| style | TEXT | | 风格 |
| text_model / image_model / video_model | TEXT | | 各阶段模型选择 |
| image_resolution / video_resolution | TEXT | | 分辨率 |
| created_at / updated_at | TEXT | | |

### book_bible（M1）
| 列 | 类型 | 用途 |
|---|---|---|
| project_id | TEXT PK, FK→project | 一对一 |
| content | TEXT | JSON 全书设定 |
| updated_at | TEXT | |

### step_artifact（M1）
| 列 | 类型 | 索引 | 用途 |
|---|---|---|---|
| id | TEXT PK | | |
| project_id | TEXT | idx_project | FK→project |
| episode_index | INTEGER | idx_episode | 集序号（默认 0） |
| step_name | TEXT | idx_project | outline/mainline/novel/storyboard/... |
| status | TEXT | | success/failed |
| content | TEXT | | JSON 产物 |
| task_id | TEXT | | 对应 Sidecar task |
| model_id | TEXT | | 使用的节点 ID |
| created_at / updated_at | TEXT | | |

> 步骤顺序：outline → mainline → novel → storyboard → characters → scenes → props → keyframes → prompts → output（M1 实现前 4 步；M2-M5 接后 6 步）。级联失效由 `ProjectStore.invalidate_after(project_id, step_name)` 实现。

### task
| 列 | 类型 | 索引 | 用途 |
|---|---|---|---|
| id | TEXT PK | | 任务 UUID |
| node_id | TEXT | idx_node | 能力节点 |
| params | TEXT | | JSON |
| route_mode | TEXT | | byok / relay |
| watermark_level | TEXT | | standard / light / clean |
| byok_key_ref | TEXT | | BYOK 引用（M0 内存映射） |
| status | TEXT | idx_status | pending/running/success/failed/canceled |
| progress | INTEGER | | 0-100 |
| result | TEXT | | JSON |
| error | TEXT | | 失败原因 |
| compliance_token | TEXT | | 🔴 令牌（M0 结构校验） |
| operator | TEXT | | 用户/设备 |
| created_at / updated_at | TEXT | | ISO8601 |

### audit_log（合规骨架核心）
| 列 | 类型 | 索引 | 用途 |
|---|---|---|---|
| id | INTEGER PK | | |
| task_id | TEXT | idx_task | |
| node_id | TEXT | idx_node | |
| compliance_level | TEXT | | green/yellow/red |
| route_mode | TEXT | | |
| watermark_level | TEXT | | |
| asset_hashes | TEXT | | JSON list of sha256 |
| auth_record_id | TEXT | | 🔴 授权记录 ID |
| operator | TEXT | | |
| occurred_at | TEXT | | |
| uploaded | INTEGER | | 0/1 已上报云端 |

策略：本地保留 90 天（已上传则清理）；上传失败留待下次重试。

---

## B. 云后端 PostgreSQL

### user_account
| 列 | 类型 | 约束 |
|---|---|---|
| id | SERIAL PK | |
| email | VARCHAR(128) | UNIQUE |
| password_hash | VARCHAR(255) | |
| display_name | VARCHAR(64) | default '' |
| created_at | TIMESTAMPTZ | default now() |

### wallet_account / wallet_txn
| 表 | 列 | 用途 |
|---|---|---|
| wallet_account | id, user_id (FK UNIQUE), balance_cny NUMERIC(12,2), updated_at | 用户钱包 |
| wallet_txn | id, account_id (FK), direction ('in'/'out'), amount_cny, reason, task_id, occurred_at | 流水 |

### provider_key（密文存储）
| 列 | 类型 |
|---|---|
| id | SERIAL PK |
| user_id | FK → user_account |
| provider | VARCHAR(32)（deepseek / kling / jimeng / suno） |
| label | VARCHAR(64) |
| cipher | TEXT（Fernet 密文） |
| created_at | TIMESTAMPTZ |

### feature_flag
| 列 | 类型 |
|---|---|
| id | SERIAL PK |
| node_id | VARCHAR(32) UNIQUE |
| enabled | BOOLEAN default TRUE |
| reason | VARCHAR(255) |
| version_constraint | VARCHAR(32)（如 `>=0.3.0,<1.0.0`） |
| region_constraint | TEXT（JSON 列表） |
| updated_at | TIMESTAMPTZ |

### audit_record（云端聚合，≥6 个月留存）
| 列 | 类型 |
|---|---|
| id | SERIAL PK |
| task_id | VARCHAR(64), idx |
| node_id | VARCHAR(32), idx |
| user_id | INTEGER, idx |
| compliance_level / route_mode / watermark_level | VARCHAR |
| asset_hashes | TEXT（JSON） |
| auth_record_id | VARCHAR(64) |
| operator | VARCHAR(64) |
| occurred_at | TIMESTAMPTZ, idx |

### compliance_token
| 列 | 类型 |
|---|---|
| id | SERIAL PK |
| user_id | INTEGER, idx |
| node_id | VARCHAR(32) |
| jti | VARCHAR(64) UNIQUE |
| issued_at / expires_at | TIMESTAMPTZ |
| revoked | BOOLEAN |
| purpose | VARCHAR(255) |

---

## C. 迁移

- M0：`Base.metadata.create_all`（演示用）；Alembic 待接入
- 兼容策略：Sidecar 端启动时执行 `PRAGMA table_info` 检测，缺列 `ALTER TABLE ADD COLUMN`（已实测通过）