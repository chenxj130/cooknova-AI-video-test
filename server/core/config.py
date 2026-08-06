"""云后端配置。"""
from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AI_SERVER_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://aiplatform:aiplatform_dev@127.0.0.1:5432/aiplatform"
    redis_url: str = "redis://127.0.0.1:6379/0"
    jwt_secret: str = "change-me-in-production"
    jwt_alg: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7  # 7 天

    # Sidecar 握手
    sidecar_shared_secret: str = "dev-shared-secret"

    # Provider Key 加密
    secret_key: str = "dev-fernet-key-replace-in-prod-32bytes!!!!"  # 32 bytes base64-ish

    # 合规令牌（🔴 能力专用）密钥，与用户 JWT 分离——最小特权 + 独立轮换
    # 安全审计 C-6 (2026-08-06)：生产由 AI_SERVER_COMPLIANCE_TOKEN_SECRET 注入；占位符禁用
    compliance_token_secret: str = ""
    compliance_token_ttl_minutes: int = 30

    # Provider 转发白名单
    relay_allowed_providers: list[str] = ["deepseek", "kling", "jimeng", "suno"]

    # 安全审计 C-6 (2026-08-06): 环境与绑定配置
    # production: bind 0.0.0.0 / 强制真实密钥 / CORS 白名单（不可信代理后）
    # development: bind 127.0.0.1 / 占位密钥允许 / CORS 允 localhost
    environment: str = "development"
    server_host: str = "127.0.0.1"
    server_port: int = 8000
    cors_allowed_origins: list[str] = [
        "http://localhost:5173", "http://127.0.0.1:5173",
        "app://.",  # Electron file scheme (Capacitor 同源)
    ]


settings = Settings()

# 安全审计 C-6: 生产模式启动检查（fail-fast）
import logging as _cfg_log
_cfg_log.getLogger(__name__).info(
    "[config] environment=%s host=%s:%d", settings.environment,
    settings.server_host, settings.server_port,
)
if settings.environment == "production":
    _problems = []
    if settings.jwt_secret == "change-me-in-production":
        _problems.append("AI_SERVER_JWT_SECRET 仍是占位符")
    if settings.secret_key.startswith("dev-"):
        _problems.append("AI_SERVER_SECRET_KEY 仍是 dev 占位符")
    if settings.sidecar_shared_secret == "dev-shared-secret":
        _problems.append("AI_SERVER_SIDECAR_SHARED_SECRET 仍是 dev 占位符")
    if not settings.compliance_token_secret:
        _problems.append("AI_SERVER_COMPLIANCE_TOKEN_SECRET 未注入")
    if "*" in settings.cors_allowed_origins:
        _problems.append("CORS 允许通配（不允许在生产）")
    if _problems:
        raise RuntimeError(
            "[config] 生产模式启动失败，以下占位符必须替换：\n  - "
            + "\n  - ".join(_problems)
        )