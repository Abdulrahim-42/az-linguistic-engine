"""API key authentication, quota enforcement, and usage metering for AzLingo 1.0."""

import hashlib
import os
import secrets
from typing import Optional

from fastapi import Header, HTTPException, Request

try:
    import psycopg
    from psycopg.rows import dict_row
except Exception:
    psycopg = None
    dict_row = None

from services.config import DB_CONFIG, DB_PASSWORD

PLAN_DEFAULTS = {
    "free": {"char_limit": 10_000, "audio_sec_limit": 1800.0},
    "pro": {"char_limit": 1_000_000, "audio_sec_limit": 36_000.0},
    "enterprise": {"char_limit": 100_000_000, "audio_sec_limit": 3_600_000.0},
}


def is_api_key_required() -> bool:
    return os.environ.get("API_KEY_REQUIRED", "false").strip().lower() in {"1", "true", "yes"}


def _hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def _get_conn():
    if psycopg is None:
        raise RuntimeError("psycopg is not installed")
    cfg = dict(DB_CONFIG)
    if DB_PASSWORD:
        cfg["password"] = DB_PASSWORD
    return psycopg.connect(**cfg, row_factory=dict_row)


def extract_raw_key(x_api_key: Optional[str], authorization: Optional[str]) -> Optional[str]:
    if x_api_key and x_api_key.strip():
        return x_api_key.strip()
    if authorization and authorization.lower().startswith("bearer "):
        tok = authorization[7:].strip()
        return tok or None
    return None


def create_api_key(
    owner_email: str,
    plan: str = "free",
    char_limit: Optional[int] = None,
    audio_sec_limit: Optional[float] = None,
) -> dict:
    """Create a new API key, storing only its SHA-256 hash in PostgreSQL."""
    defaults = PLAN_DEFAULTS.get(plan, PLAN_DEFAULTS["free"])
    c_limit = defaults["char_limit"] if char_limit is None else int(char_limit)
    a_limit = defaults["audio_sec_limit"] if audio_sec_limit is None else float(audio_sec_limit)

    raw_key = f"azl_live_{secrets.token_hex(16)}"
    prefix = raw_key[:16]
    key_hash = _hash_key(raw_key)

    with _get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO api_keys (key_prefix, key_hash, owner_email, plan, char_limit, audio_sec_limit)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id, key_prefix, owner_email, plan, char_limit, chars_used, audio_sec_limit, audio_sec_used, is_active, created_at
            """,
            (prefix, key_hash, owner_email, plan, c_limit, a_limit),
        )
        row = dict(cur.fetchone())
        conn.commit()

    row["api_key"] = raw_key  # Returned once on creation
    return row


def list_api_keys() -> list[dict]:
    with _get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, key_prefix, owner_email, plan, char_limit, chars_used,
                   audio_sec_limit, audio_sec_used, is_active, created_at, last_used_at
            FROM api_keys
            ORDER BY id DESC
            """
        )
        return [dict(r) for r in cur.fetchall()]


def revoke_api_key(key_id: int) -> bool:
    with _get_conn() as conn, conn.cursor() as cur:
        cur.execute("UPDATE api_keys SET is_active = FALSE WHERE id = %s RETURNING id", (key_id,))
        row = cur.fetchone()
        conn.commit()
        return row is not None


def verify_and_consume(
    raw_key: Optional[str],
    endpoint: str,
    chars: int = 0,
    audio_seconds: float = 0.0,
) -> Optional[dict]:
    """Validate API key and enforce/meter character & audio-second quotas."""
    if not is_api_key_required() and not raw_key:
        return None
    if not raw_key:
        raise HTTPException(status_code=401, detail="Missing API key (X-API-Key or Bearer token)")

    key_hash = _hash_key(raw_key)
    with _get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM api_keys WHERE key_hash = %s FOR UPDATE",
            (key_hash,),
        )
        row = cur.fetchone()
        if not row or not row["is_active"]:
            raise HTTPException(status_code=401, detail="Invalid or revoked API key")

        if chars > 0 and (row["chars_used"] + chars) > row["char_limit"]:
            raise HTTPException(status_code=429, detail="TTS/NLP character quota exceeded for plan")
        if audio_seconds > 0 and (row["audio_sec_used"] + audio_seconds) > row["audio_sec_limit"]:
            raise HTTPException(status_code=429, detail="STT audio-second quota exceeded for plan")

        cur.execute(
            """
            UPDATE api_keys
            SET chars_used = chars_used + %s,
                audio_sec_used = audio_sec_used + %s,
                last_used_at = NOW()
            WHERE id = %s
            """,
            (int(chars), float(audio_seconds), row["id"]),
        )
        cur.execute(
            """
            INSERT INTO api_usage_logs (api_key_id, endpoint, chars_billed, audio_seconds_billed)
            VALUES (%s, %s, %s, %s)
            """,
            (row["id"], endpoint, int(chars), float(audio_seconds)),
        )
        conn.commit()
        return dict(row)


async def require_api_key(
    request: Request,
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
) -> Optional[str]:
    """FastAPI dependency that enforces API key when ``API_KEY_REQUIRED=true``."""
    raw_key = extract_raw_key(x_api_key, authorization)
    if is_api_key_required() and not raw_key:
        raise HTTPException(status_code=401, detail="Missing API key (X-API-Key or Bearer token)")
    return raw_key


def require_admin_secret(
    x_admin_secret: Optional[str] = Header(default=None, alias="X-Admin-Secret"),
) -> None:
    expected = os.environ.get("ADMIN_API_SECRET", "").strip()
    if not expected or x_admin_secret != expected:
        raise HTTPException(status_code=403, detail="Invalid or missing X-Admin-Secret")
