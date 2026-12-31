"""Encryption of complaint text at rest (Fernet = AES-128-CBC + HMAC).

* Complaint text (`Grievance.raw_text`, `normalized_text`) is stored as `enc:v1:<token>` and decrypted transparently on read.
* Keys: `DATA_ENCRYPTION_KEY` (one or more Fernet keys, comma separated; the FIRST encrypts, all of them can decrypt, so keys can be rotated).
  If it is not set, a key is derived from SECRET_KEY - fine for development, but then rotating SECRET_KEY makes stored complaints unreadable.
* Old plaintext rows stay readable (no prefix = returned as is) and are encrypted the next time they are written.
* A wrong/missing key never crashes a request: the text shows as "[encrypted - key unavailable]".
Generate a key:  python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
"""
import base64
import hashlib
import logging
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from sqlalchemy.types import Text, TypeDecorator

from app.core.config import settings

logger = logging.getLogger(__name__)
PREFIX = "enc:v1:"
UNREADABLE = "[encrypted - key unavailable]"
_cache = {"sig": None, "fernet": None}


def _build() -> Optional[MultiFernet]:
    raw = [k.strip() for k in (settings.DATA_ENCRYPTION_KEY or "").split(",") if k.strip()]
    if raw:
        return MultiFernet([Fernet(k.encode()) for k in raw])
    derived = base64.urlsafe_b64encode(hashlib.sha256(("complaint-text:" + settings.SECRET_KEY).encode()).digest())
    return MultiFernet([Fernet(derived)])


def _fernet() -> Optional[MultiFernet]:
    sig = (settings.DATA_ENCRYPTION_KEY, settings.SECRET_KEY)
    if _cache["sig"] != sig:
        try:
            _cache["fernet"] = _build()
        except Exception as exc:  # noqa: BLE001  (malformed key)
            logger.error("DATA_ENCRYPTION_KEY is invalid (%s); complaint text cannot be encrypted or read.", exc)
            _cache["fernet"] = None
        _cache["sig"] = sig
    return _cache["fernet"]


def encrypt_text(value: Optional[str]) -> Optional[str]:
    if value is None or value.startswith(PREFIX) or not settings.ENCRYPT_AT_REST:
        return value
    f = _fernet()
    if f is None:
        raise RuntimeError("Encryption is enabled but DATA_ENCRYPTION_KEY is invalid")   # never store plaintext silently
    return PREFIX + f.encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_text(value: Optional[str]) -> Optional[str]:
    if value is None or not value.startswith(PREFIX):
        return value
    f = _fernet()
    if f is None:
        return UNREADABLE
    try:
        return f.decrypt(value[len(PREFIX):].encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        logger.warning("A stored complaint could not be decrypted (wrong DATA_ENCRYPTION_KEY?).")
        return UNREADABLE


class EncryptedText(TypeDecorator):
    """Text column that is encrypted on write and decrypted on read."""
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return encrypt_text(value)

    def process_result_value(self, value, dialect):
        return decrypt_text(value)
