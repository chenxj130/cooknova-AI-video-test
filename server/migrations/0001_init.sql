-- 初始迁移（M0 演示用 Base.metadata.create_all；Alembic 后续迭代接入）
-- 表结构由 SQLAlchemy 模型自动创建；此处留作运维参考。

-- 用户
CREATE TABLE IF NOT EXISTS user_account (
    id SERIAL PRIMARY KEY,
    email VARCHAR(128) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    display_name VARCHAR(64) DEFAULT '',
    created_at TIMESTAMPTZ DEFAULT now()
);

-- 钱包
CREATE TABLE IF NOT EXISTS wallet_account (
    id SERIAL PRIMARY KEY,
    user_id INTEGER UNIQUE REFERENCES user_account(id) ON DELETE CASCADE,
    balance_cny NUMERIC(12,2) DEFAULT 0,
    updated_at TIMESTAMPTZ DEFAULT now()
);
CREATE TABLE IF NOT EXISTS wallet_txn (
    id SERIAL PRIMARY KEY,
    account_id INTEGER REFERENCES wallet_account(id) ON DELETE CASCADE,
    direction VARCHAR(8) CHECK (direction IN ('in','out')),
    amount_cny NUMERIC(12,2),
    reason VARCHAR(64),
    task_id VARCHAR(64) DEFAULT '',
    occurred_at TIMESTAMPTZ DEFAULT now()
);

-- 审计 + 合规令牌
CREATE TABLE IF NOT EXISTS audit_record (
    id SERIAL PRIMARY KEY,
    task_id VARCHAR(64),
    node_id VARCHAR(32),
    user_id INTEGER DEFAULT 0,
    compliance_level VARCHAR(8),
    route_mode VARCHAR(8),
    watermark_level VARCHAR(16),
    asset_hashes TEXT DEFAULT '[]',
    auth_record_id VARCHAR(64) DEFAULT '',
    operator VARCHAR(64) DEFAULT '',
    occurred_at TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_audit_task ON audit_record(task_id);
CREATE INDEX IF NOT EXISTS idx_audit_node ON audit_record(node_id);
CREATE INDEX IF NOT EXISTS idx_audit_time ON audit_record(occurred_at);

CREATE TABLE IF NOT EXISTS compliance_token (
    id SERIAL PRIMARY KEY,
    user_id INTEGER,
    node_id VARCHAR(32),
    jti VARCHAR(64) UNIQUE,
    issued_at TIMESTAMPTZ DEFAULT now(),
    expires_at TIMESTAMPTZ,
    revoked BOOLEAN DEFAULT FALSE,
    purpose VARCHAR(255) DEFAULT ''
);

-- 远程开关
CREATE TABLE IF NOT EXISTS feature_flag (
    id SERIAL PRIMARY KEY,
    node_id VARCHAR(32) UNIQUE,
    enabled BOOLEAN DEFAULT TRUE,
    reason VARCHAR(255) DEFAULT '',
    version_constraint VARCHAR(32) DEFAULT '',
    region_constraint TEXT DEFAULT '[]',
    updated_at TIMESTAMPTZ DEFAULT now()
);

-- Provider Key（密文）
CREATE TABLE IF NOT EXISTS provider_key (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES user_account(id) ON DELETE CASCADE,
    provider VARCHAR(32),
    label VARCHAR(64) DEFAULT '',
    cipher TEXT,
    created_at TIMESTAMPTZ DEFAULT now()
);