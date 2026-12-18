import base64
import hashlib
from cryptography.fernet import Fernet, MultiFernet

from app.core.config import settings


def _get_cipher() -> MultiFernet:
    """Resolve MultiFernet cipher supporting zero-downtime key rotation via ENCRYPTION_KEY_PREVIOUS."""
    if settings.encryption_key:
        keys = [Fernet(settings.encryption_key.encode("utf-8"))]
        if settings.encryption_key_previous:
            keys.append(Fernet(settings.encryption_key_previous.encode("utf-8")))
        return MultiFernet(keys)

    if settings.app_env not in ("development", "test"):
        raise RuntimeError("ENCRYPTION_KEY must be set in non-development environments.")

    digest = hashlib.sha256(settings.jwt_secret_key.encode("utf-8")).digest()
    derived = base64.urlsafe_b64encode(digest)
    return MultiFernet([Fernet(derived)])


def encrypt_sensitive(value: str | None) -> str | None:
    """Encrypt sensitive fields at rest."""
    if value is None or value == "":
        return value
    return _get_cipher().encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_sensitive(token: str | None) -> str | None:
    """Decrypt sensitive fields retrieved from database (supports prior rotated keys)."""
    if token is None or token == "":
        return token
    return _get_cipher().decrypt(token.encode("utf-8")).decode("utf-8")


def rotate_encrypted_token(token: str | None) -> str | None:
    """Re-encrypt an existing ciphertext under the current primary ENCRYPTION_KEY."""
    if token is None or token == "":
        return token
    return _get_cipher().rotate(token.encode("utf-8")).decode("utf-8")
