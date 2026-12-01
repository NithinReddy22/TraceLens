import base64
import hashlib
import re

from app.config import get_settings

_SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_-]{12,}"),
    re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._-]+", re.IGNORECASE),
]


def _keystream(secret: str, length: int) -> bytes:
    digest = hashlib.sha256(secret.encode("utf-8")).digest()
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hashlib.sha256(digest + counter.to_bytes(4, "big")).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def encrypt_api_key(plain_key: str) -> str:
    """Obfuscate an API key at rest using the server-side secret key."""
    if not plain_key:
        return ""
    secret = get_settings().tracelens_secret_key
    raw = plain_key.encode("utf-8")
    stream = _keystream(secret, len(raw))
    xored = bytes(a ^ b for a, b in zip(raw, stream))
    return "enc:v1:" + base64.urlsafe_b64encode(xored).decode("ascii")


def decrypt_api_key(stored_key: str) -> str:
    if not stored_key:
        return ""
    if not stored_key.startswith("enc:v1:"):
        return stored_key
    secret = get_settings().tracelens_secret_key
    payload = base64.urlsafe_b64decode(stored_key[len("enc:v1:"):].encode("ascii"))
    stream = _keystream(secret, len(payload))
    plain = bytes(a ^ b for a, b in zip(payload, stream))
    return plain.decode("utf-8")


def mask_api_key(plain_key: str) -> str:
    if not plain_key:
        return ""
    if len(plain_key) <= 8:
        return "****"
    return f"{plain_key[:4]}...{plain_key[-4:]}"


def sanitize_text(text: str | None, redact_pii: bool = False) -> str | None:
    if text is None:
        return None
    cleaned = text
    for pat in _SECRET_PATTERNS:
        cleaned = pat.sub("[REDACTED_SECRET]", cleaned)
    if redact_pii:
        cleaned = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[REDACTED_EMAIL]", cleaned)
    return cleaned
