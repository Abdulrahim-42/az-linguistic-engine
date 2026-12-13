"""Shared Telegram channel storage client for ml-engine.

Used by:
- youtube_pipeline_service (upload segments during ingest, download on-demand)
- training_service (hydrate missing local audio during dataset preparation)
- run/sync-telegram-storage.py (backfill missing uploads and prune local files)
"""

import logging
import os
import time
from pathlib import Path

import requests

from services import config  # noqa: F401  (loads root .env into os.environ)

logger = logging.getLogger(__name__)

TG_API = "https://api.telegram.org"
MAX_BOT_UPLOAD_BYTES = 49 * 1024 * 1024  # Telegram Bot API sendDocument limit is 50 MB
_SESSION = requests.Session()


def credentials() -> tuple[str, str]:
    token = (os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_TOKEN") or "").strip()
    chat_id = (os.getenv("TELEGRAM_STORAGE_CHAT_ID") or "").strip()
    return token, chat_id


def is_configured() -> bool:
    token, chat_id = credentials()
    return bool(token and chat_id)


def _extract_media(payload: dict) -> tuple[str, int | None]:
    result = payload.get("result") or {}
    media = (
        result.get("document")
        or result.get("video")
        or result.get("audio")
        or result.get("voice")
        or result.get("video_note")
    )
    if not media or not media.get("file_id"):
        raise RuntimeError(f"Telegram upload returned no media file_id: {str(payload)[:200]}")
    return media["file_id"], result.get("message_id")


def _upload(
    path: str | Path, caption: str = "", mime_type: str | None = None
) -> tuple[str | None, int | None]:
    """Upload a local file; returns (file_id, message_id) or (None, None)."""
    token, chat_id = credentials()
    if not token or not chat_id:
        return None, None
    file_path = Path(path)
    if not file_path.exists() or file_path.stat().st_size == 0:
        logger.warning("Telegram upload skipped, missing/empty file: %s", file_path)
        return None, None
    if file_path.stat().st_size > MAX_BOT_UPLOAD_BYTES:
        raise ValueError(
            f"File exceeds Telegram Bot API 50 MB upload limit ({file_path.stat().st_size} bytes): {file_path.name}"
        )

    guessed_mime = mime_type or (
        "audio/ogg" if file_path.suffix.lower() in {".ogg", ".oga", ".opus"} else "audio/wav"
    )
    safe_caption = (caption or file_path.name)[:1024]

    for attempt in range(3):
        with file_path.open("rb") as handle:
            response = _SESSION.post(
                f"{TG_API}/bot{token}/sendDocument",
                data={"chat_id": chat_id, "caption": safe_caption},
                files={"document": (file_path.name, handle, guessed_mime)},
                timeout=120,
            )
        if response.status_code == 429 and attempt < 2:
            retry_after = response.headers.get("retry-after", "3")
            wait_s = float(retry_after) if str(retry_after).isdigit() else 3.0
            time.sleep(wait_s + 0.5)
            continue
        response.raise_for_status()
        return _extract_media(response.json())

    return None, None


def upload_file(path: str | Path, caption: str = "", mime_type: str | None = None) -> str | None:
    """Upload a local file to TELEGRAM_STORAGE_CHAT_ID. Returns file_id or None."""
    file_id, _ = _upload(path, caption, mime_type)
    return file_id


def upload_file_with_message(
    path: str | Path, caption: str = "", mime_type: str | None = None
) -> tuple[str | None, int | None]:
    """Upload a local file; returns (file_id, message_id). The message_id is what
    later lets delete_message() remove this audio from the channel."""
    return _upload(path, caption, mime_type)


def delete_message(message_id: int | None) -> bool:
    """Delete a previously uploaded message from the storage channel (best effort)."""
    token, chat_id = credentials()
    if not token or not chat_id or not message_id:
        return False
    try:
        response = _SESSION.post(
            f"{TG_API}/bot{token}/deleteMessage",
            data={"chat_id": chat_id, "message_id": int(message_id)},
            timeout=30,
        )
        response.raise_for_status()
        return bool(response.json().get("ok"))
    except Exception as exc:  # noqa: BLE001 — best-effort cleanup
        logger.warning("deleteMessage %s failed: %s", message_id, exc)
        return False


def download_bytes(file_id: str) -> bytes | None:
    """Download a stored file_id from Telegram into memory."""
    token, _ = credentials()
    if not token or not file_id:
        return None
    info = _SESSION.get(
        f"{TG_API}/bot{token}/getFile",
        params={"file_id": file_id},
        timeout=30,
    )
    info.raise_for_status()
    file_path = info.json()["result"]["file_path"]
    resp = _SESSION.get(
        f"{TG_API}/file/bot{token}/{file_path}",
        timeout=120,
    )
    resp.raise_for_status()
    return resp.content


def download_file(file_id: str, dest_path: str | Path) -> Path | None:
    """Download a stored file_id from Telegram to dest_path."""
    token, _ = credentials()
    if not token or not file_id:
        return None
    dest = Path(dest_path)
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    info = _SESSION.get(
        f"{TG_API}/bot{token}/getFile",
        params={"file_id": file_id},
        timeout=30,
    )
    info.raise_for_status()
    file_path = info.json()["result"]["file_path"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    with _SESSION.get(
        f"{TG_API}/file/bot{token}/{file_path}",
        stream=True,
        timeout=120,
    ) as resp:
        resp.raise_for_status()
        with dest.open("wb") as handle:
            for chunk in resp.iter_content(1 << 16):
                handle.write(chunk)
    return dest
