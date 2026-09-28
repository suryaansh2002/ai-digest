"""Encryption for everything AutoApply used to trust the local filesystem/OS
keyring with: the LLM API key in `AppConfig` and the Playwright browser-session
blob in GridFS. Fernet (symmetric, authenticated) keyed by `AUTOAPPLY_ENCRYPTION_KEY`.

Generate a key once with:
    python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
and set it as the AUTOAPPLY_ENCRYPTION_KEY Render env var. Losing this key makes
every encrypted document unrecoverable — it is not stored anywhere else.
"""
from __future__ import annotations

from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from autoapply.config import settings


class EncryptionNotConfigured(RuntimeError):
    pass


@lru_cache
def _cipher() -> Fernet:
    key = settings.encryption_key
    if not key:
        raise EncryptionNotConfigured(
            "AUTOAPPLY_ENCRYPTION_KEY is not set — generate one with "
            "`Fernet.generate_key()` and set it before storing any secret or "
            "browser session."
        )
    return Fernet(key.encode() if isinstance(key, str) else key)


def encrypt_bytes(data: bytes) -> bytes:
    return _cipher().encrypt(data)


def decrypt_bytes(token: bytes) -> bytes:
    try:
        return _cipher().decrypt(token)
    except InvalidToken as e:
        raise EncryptionNotConfigured(
            "Decryption failed — AUTOAPPLY_ENCRYPTION_KEY doesn't match the key "
            "this data was encrypted with (rotated/lost key, or corrupted data)."
        ) from e


def encrypt_str(text: str) -> str:
    return encrypt_bytes(text.encode("utf-8")).decode("ascii")


def decrypt_str(token: str) -> str:
    return decrypt_bytes(token.encode("ascii")).decode("utf-8")
