"""Gemini transcription assist — owner-approved exception (sovereignty-position.md §8).

Scope: candidate transcripts for HUMAN verification. Never ground truth by itself.
Free tier only: paced calls + 429 backoff. Collection must never depend on this —
every function returns a result dict, never raises for quota/network problems.
"""

import base64
import logging
import mimetypes
import os
import time
from pathlib import Path

import requests

from services import config  # noqa: F401  (loads root .env into os.environ)

logger = logging.getLogger(__name__)

API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_MODEL = "gemini-2.5-flash"
# Free tier is roughly 10-15 RPM; pace below that to avoid constant 429s.
MIN_INTERVAL_SECONDS = float(os.getenv("GEMINI_MIN_INTERVAL", "6"))
MAX_RETRIES = 4
REQUEST_TIMEOUT = 120

TRANSCRIBE_PROMPT = (
    "Verbatim transcription of the speech in the language spoken. "
    "Output only the transcription text, no commentary."
)

GENDER_PROMPT = (
    "Listen to this audio clip and determine the gender of the speaker. "
    "Output exactly one word: male, female, or unknown."
)

_last_call_at = 0.0


def is_configured() -> bool:
    return bool(os.getenv("GEMINI_API_KEY", "").strip())


def model_name() -> str:
    return os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_MODEL


def _guess_mime(path: Path) -> str:
    mime, _ = mimetypes.guess_type(str(path))
    if mime:
        return mime
    suffix = path.suffix.lower()
    return {
        ".wav": "audio/wav",
        ".ogg": "audio/ogg",
        ".oga": "audio/ogg",
        ".opus": "audio/ogg",
        ".mp3": "audio/mpeg",
        ".m4a": "audio/mp4",
        ".flac": "audio/flac",
        ".webm": "audio/webm",
    }.get(suffix, "application/octet-stream")


def _pace() -> None:
    global _last_call_at
    wait = MIN_INTERVAL_SECONDS - (time.time() - _last_call_at)
    if wait > 0:
        time.sleep(wait)
    _last_call_at = time.time()


def _parse_text(payload: dict) -> str:
    if payload.get("promptFeedback", {}).get("blockReason"):
        raise RuntimeError(f"blocked: {payload['promptFeedback']['blockReason']}")
    candidates = payload.get("candidates") or []
    if not candidates:
        raise RuntimeError(f"no candidates in response: {str(payload)[:300]}")
    parts = candidates[0].get("content", {}).get("parts") or []
    text = "".join(part.get("text", "") for part in parts).strip()
    if not text:
        raise RuntimeError("empty transcript")
    return text


def transcribe_bytes(data: bytes, mime_type: str = "audio/wav") -> dict:
    """Transcribe raw audio bytes. Returns {ok, text|error} — never raises."""
    if not is_configured():
        return {"ok": False, "error": "GEMINI_API_KEY not configured (.env)"}
    if not data:
        return {"ok": False, "error": "empty audio"}

    body = {
        "contents": [
            {
                "parts": [
                    {
                        "inline_data": {
                            "mime_type": mime_type,
                            "data": base64.b64encode(data).decode("ascii"),
                        }
                    },
                    {"text": TRANSCRIBE_PROMPT},
                ]
            }
        ]
    }
    return _post_with_retries(body)


def _post_with_retries(body: dict) -> dict:
    """POST a generateContent body. Returns {ok, text|error} — never raises."""
    if not is_configured():
        return {"ok": False, "error": "GEMINI_API_KEY not configured (.env)"}
    url = f"{API_BASE}/{model_name()}:generateContent"
    headers = {"x-goog-api-key": os.getenv("GEMINI_API_KEY", "").strip()}

    delay = 5.0
    last_error = "unknown"
    for attempt in range(MAX_RETRIES + 1):
        _pace()
        try:
            response = requests.post(
                url, json=body, headers=headers, timeout=REQUEST_TIMEOUT
            )
            if response.status_code == 429:
                retry_after = response.headers.get("retry-after")
                last_error = "429 rate limited"
                sleep_for = float(retry_after) if retry_after and retry_after.isdigit() else delay
                logger.warning(
                    "Gemini 429 (attempt %s), sleeping %.0fs — %s",
                    attempt + 1, sleep_for, response.text[:200],
                )
                time.sleep(sleep_for)
                delay = min(delay * 2, 60)
                continue
            if response.status_code == 404:
                return {
                    "ok": False,
                    "error": f"model '{model_name()}' not found — set GEMINI_MODEL in .env",
                }
            if response.status_code in (401, 403):
                return {"ok": False, "error": f"Gemini auth failed ({response.status_code}) — check GEMINI_API_KEY"}
            response.raise_for_status()
            return {"ok": True, "text": _parse_text(response.json())}
        except requests.RequestException as exc:
            last_error = str(exc)[:300]
            logger.warning("Gemini call failed (attempt %s): %s", attempt + 1, last_error)
            time.sleep(delay)
            delay = min(delay * 2, 60)
        except (KeyError, IndexError, ValueError, RuntimeError) as exc:
            return {"ok": False, "error": str(exc)[:300]}

    return {"ok": False, "error": f"retries exhausted: {last_error}"}


def classify_gender_bytes(data: bytes, mime_type: str = "audio/wav") -> dict:
    """Classify speaker gender from raw audio. Returns {ok, gender|error} — never raises.

    gender ∈ {male, female, unknown}. NOTE: this is metadata (sovereignty §8
    covers the audio processing); it is NOT training text and never replaces
    the human transcript-verify gate.
    """
    if not data:
        return {"ok": False, "error": "empty audio"}
    body = {
        "contents": [
            {
                "parts": [
                    {
                        "inline_data": {
                            "mime_type": mime_type,
                            "data": base64.b64encode(data).decode("ascii"),
                        }
                    },
                    {"text": GENDER_PROMPT},
                ]
            }
        ]
    }
    result = _post_with_retries(body)
    if not result.get("ok"):
        return {"ok": False, "error": result.get("error", "unknown")}
    text = (result.get("text") or "").lower().strip().strip(".,;:!?\"'()[]")
    first_word = text.split()[0] if text else ""
    # exact single-word replies first
    if first_word in ("female", "qadın", "qadin", "woman"):
        gender = "female"
    elif first_word in ("male", "kişi", "kisi", "man"):
        gender = "male"
    else:
        # fallback: word appears anywhere ("the speaker is female") — check
        # "female" FIRST because it contains "male" as a substring
        if "female" in text or "qadın" in text or "woman" in text:
            gender = "female"
        elif "male" in text or "kişi" in text:
            gender = "male"
        else:
            gender = "unknown"
    return {"ok": True, "gender": gender}


def classify_gender_file(path: str | Path) -> dict:
    """Classify speaker gender of a local audio file. Returns {ok, gender|error}."""
    file_path = Path(path)
    if not file_path.exists():
        return {"ok": False, "error": f"file not found: {file_path}"}
    try:
        data = file_path.read_bytes()
    except OSError as exc:
        return {"ok": False, "error": f"read failed: {exc}"}
    return classify_gender_bytes(data, _guess_mime(file_path))


def transcribe_file(path: str | Path) -> dict:
    """Transcribe a local audio file. Returns {ok, text|error} — never raises."""
    file_path = Path(path)
    if not file_path.exists():
        return {"ok": False, "error": f"file not found: {file_path}"}
    try:
        data = file_path.read_bytes()
    except OSError as exc:
        return {"ok": False, "error": f"read failed: {exc}"}
    return transcribe_bytes(data, _guess_mime(file_path))
