"""Sidecar 配置。所有密钥/路径经 pydantic-settings 校验，绝不日志明文。"""
from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AI_", env_file=".env", extra="ignore")

    # 服务
    host: str = "127.0.0.1"
    port: int = 7680
    log_level: str = "INFO"

    # 本地存储
    data_dir: Path = Path("./.ai_platform")
    sqlite_path: Path = Path("./.ai_platform/sidecar.db")

    # 合规骨架
    audit_local_retention_days: int = 90
    audit_upload_to_server: bool = True
    relay_server_url: str = "http://127.0.0.1:8000"
    relay_auth_token: str = "dev-shared-secret"  # 与云后端握手；生产用 mTLS/JWT
    client_version: str = "0.3.0"
    client_region: str = "CN"

    # 云端开关同步
    feature_flags_sync_interval_seconds: int = 300

    # 默认 Provider（可由 Provider Adapter 覆盖）
    deepseek_api_base: str = "https://api.deepseek.com/v1"
    kling_api_base: str = "https://api.klingai.com/v1"
    jimeng_api_base: str = "https://ark.cn-beijing.volces.com/api/v3"

    # 合规令牌（🔴 能力专用）验签密钥——必须与 server 同值
    # 安全审计 C-6: 由 AI_COMPLIANCE_TOKEN_SECRET 注入；占位符禁用
    compliance_token_secret: str = ""
    compliance_token_alg: str = "HS256"

    @property
    def byok_vault_path(self) -> Path:
        return self.data_dir / "byok_vault.json.enc"

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_dirs()