import base64
import getpass
import hashlib
import hmac
import json
import secrets
import time
from typing import Optional, Tuple

import bcrypt


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode((encoded + padding).encode("ascii"))


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    if not password:
        raise ValueError("Password cannot be empty.")
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Safely verify a plaintext password against a bcrypt hash."""
    if not password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(
    *,
    username: str,
    secret_key: str,
    ttl_hours: int = 24,
) -> Tuple[str, int]:
    """Create a zero-dependency HMAC-SHA256 signed expiring token."""
    if not secret_key:
        raise ValueError("AUTH_SECRET_KEY must not be empty.")
    now = int(time.time())
    expires_in = max(ttl_hours, 1) * 3600
    payload = {
        "sub": username,
        "iat": now,
        "exp": now + expires_in,
        "jti": secrets.token_hex(8),
    }
    payload_b64 = _b64url_encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    signature = hmac.new(
        secret_key.encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return f"{payload_b64}.{_b64url_encode(signature)}", expires_in


def verify_access_token(*, token: str, secret_key: str) -> Optional[str]:
    """Verify token signature and expiration; return username or None."""
    if not token or not secret_key or "." not in token:
        return None
    parts = token.split(".")
    if len(parts) != 2:
        return None
    payload_b64, sig_b64 = parts
    expected_sig_b64 = _b64url_encode(
        hmac.new(
            secret_key.encode("utf-8"),
            payload_b64.encode("ascii"),
            hashlib.sha256,
        ).digest()
    )
    if not hmac.compare_digest(expected_sig_b64, sig_b64):
        return None
    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except (ValueError, TypeError, json.JSONDecodeError):
        return None

    exp = payload.get("exp")
    sub = payload.get("sub")
    if not isinstance(exp, int) or not isinstance(sub, str) or not sub:
        return None
    if exp <= int(time.time()):
        return None
    return sub


if __name__ == "__main__":
    pw = getpass.getpass("Enter password to hash (hidden): ")
    confirm = getpass.getpass("Confirm password (hidden): ")
    if pw != confirm:
        raise SystemExit("Passwords do not match.")
    print(f"AUTH_PASSWORD_HASH={hash_password(pw)}")
    print(f"AUTH_SECRET_KEY={secrets.token_urlsafe(32)}")
