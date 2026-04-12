import base64
import hashlib
import hmac
import os
import time
from datetime import datetime, timedelta

from services.config import ADMIN_SESSION_MINUTES


MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 15


def hash_pin(pin: str, salt: str | None = None):
    salt_bytes = os.urandom(16) if salt is None else base64.b64decode(salt.encode("utf-8"))
    derived = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt_bytes, 120000)
    return (
        base64.b64encode(derived).decode("utf-8"),
        base64.b64encode(salt_bytes).decode("utf-8"),
    )


def verify_pin(pin: str, expected_hash: str, salt: str):
    computed_hash, _ = hash_pin(pin, salt)
    return hmac.compare_digest(computed_hash, expected_hash)


def admin_session_expires_at():
    return time.time() + (ADMIN_SESSION_MINUTES * 60)


def is_admin_session_active(session: dict):
    return bool(session.get("admin_authenticated") and session.get("admin_expires_at", 0) > time.time())


def build_lockout_timestamp():
    return datetime.utcnow() + timedelta(minutes=LOCKOUT_MINUTES)
