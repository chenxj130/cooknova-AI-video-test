"""安全工具：JWT、密码哈希、Provider Key 加密。"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from cryptography.fernet import Fernet
from passlib.context import CryptContext

from .config import settings

_pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
# M0 演示：基于 secret_key 派生 32-byte Fernet key
# 安全审计 C-6 (2026-08-06)：占位字符串更改为显式警示前缀。
# ⚠️ 严禁在生产使用此占位符；生产必须用 KMS / Vault / Sealed Secrets 注入真密钥。
_DEFAULT_DEV_KEY = "__PLACEHOLDER_DO_NOT_USE_IN_PROD__"

if settings.secret_key == "dev-fernet-key-replace-in-prod-32bytes!!!!":
    _FERNET_KEY = Fernet.generate_key()  # dev 模式：每次启动随机，重启即丢
    import logging as _l
    _l.getLogger(__name__).warning(
        "[security] 正在使用 dev 占位 Fernet key；所有加密的 Provider Key "
        "重启后会丢失。生产务必通过环境变量 AI_FERNET_KEY 注入 32-byte URL-safe base64。"
    )
elif settings.secret_key == _DEFAULT_DEV_KEY:
    _FERNET_KEY = Fernet.generate_key()
else:
    _FERNET_KEY = settings.secret_key.encode() if isinstance(settings.secret_key, str) else settings.secret_key
_fernet = Fernet(_FERNET_KEY)


def hash_password(p: str) -> str:
    return _pwd.hash(p)


def verify_password(p: str, hashed: str) -> bool:
    return _pwd.verify(p, hashed)


def create_access_token(sub: str, claims: dict[str, Any] | None = None) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {"sub": sub, "exp": expire, **(claims or {})}
    # pyjwt ≥ 2.0 返回 str (不再需要 .decode())
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_alg)


def decode_access_token(token: str) -> dict:
    # 显式校验签名算法 + 过期时间（pyjwt 默认会校验 exp）
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_alg])


def encrypt_provider_key(plain: str) -> str:
    return _fernet.encrypt(plain.encode()).decode()


def decrypt_provider_key(cipher: str) -> str:
    return _fernet.decrypt(cipher.encode()).decode()