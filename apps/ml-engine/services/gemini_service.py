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
DEFAULT_MODEL = "gemini-3.6-flash"
DEFAULT_FALLBACK_MODELS = ("gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.7-flash", "gemini-3.1-flash-lite")
# Free tier is roughly 10-15 RPM; pace below that to avoid constant 429s.
MIN_INTERVAL_SECONDS = float(os.getenv("GEMINI_MIN_INTERVAL", "5"))
MAX_RETRIES = 2
REQUEST_TIMEOUT = 45
UNHEALTHY_COOLDOWN_SECONDS = 180.0

TRANSCRIBE_PROMPT = (
    "Verbatim transcription of the Azerbaijani speech in this audio "
    "(use standard Azerbaijani orthography: ə, ğ, ı, ö, ü, ç, ş). "
    "If there is no intelligible speech, return an empty response. "
    "Output only the transcription text, no commentary."
)

GENDER_PROMPT = (
    "Listen to this audio clip and determine the gender of the speaker. "
    "Output exactly one word: male, female, or unknown."
)

_last_call_at = 0.0
_unhealthy_until: dict[str, float] = {}
_stats: dict = {
    "calls": 0,
    "ok": 0,
    "rate_limited_429": 0,
    "server_errors": 0,
    "last_model": None,
    "last_error": None,
    "last_error_at": None,
    "last_ok_at": None,
}


def get_status() -> dict:
    """Return live Gemini API key, model chain, cooldown, and quota-counter status."""
    now = time.time()
    cooldowns = {
        m: round(until - now, 1)
        for m, until in _unhealthy_until.items()
        if until > now
    }
    return {
        "configured": is_configured(),
        "primary_model": model_name(),
        "healthy_models": model_chain(),
        "cooldowns_seconds": cooldowns,
        "stats": dict(_stats),
    }


def is_configured() -> bool:
    return bool(os.getenv("GEMINI_API_KEY", "").strip())


def model_name() -> str:
    return os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_MODEL


def model_chain() -> list[str]:
    """Ordered unique candidate models: configured primary first, then healthy fallbacks."""
    raw = os.getenv("GEMINI_FALLBACK_MODELS", "").strip()
    fallbacks = [m.strip() for m in raw.split(",") if m.strip()] if raw else list(DEFAULT_FALLBACK_MODELS)
    ordered: list[str] = []
    for m in [model_name(), *fallbacks]:
        if m and m not in ordered:
            ordered.append(m)
    now = time.time()
    healthy = [m for m in ordered if _unhealthy_until.get(m, 0.0) <= now]
    return healthy or ordered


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
    """POST a generateContent body across model_chain(). Never raises."""
    if not is_configured():
        return {"ok": False, "error": "GEMINI_API_KEY not configured (.env)"}
    headers = {"x-goog-api-key": os.getenv("GEMINI_API_KEY", "").strip()}

    last_error = "unknown"
    for candidate_model in model_chain():
        url = f"{API_BASE}/{candidate_model}:generateContent"
        delay = 3.0
        for attempt in range(MAX_RETRIES + 1):
            _pace()
            _stats["calls"] += 1
            try:
                response = requests.post(
                    url, json=body, headers=headers, timeout=REQUEST_TIMEOUT
                )
                if response.status_code == 429:
                    _stats["rate_limited_429"] += 1
                    retry_after = response.headers.get("retry-after")
                    last_error = f"{candidate_model}: 429 rate limited"
                    _stats["last_error"] = last_error
                    _stats["last_error_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                    sleep_for = float(retry_after) if retry_after and retry_after.isdigit() else delay
                    if sleep_for > 15 or attempt == MAX_RETRIES:
                        _unhealthy_until[candidate_model] = time.time() + UNHEALTHY_COOLDOWN_SECONDS
                        break
                    logger.warning(
                        "Gemini 429 [%s] (attempt %s), sleeping %.0fs",
                        candidate_model, attempt + 1, sleep_for,
                    )
                    time.sleep(sleep_for)
                    delay = min(delay * 2, 15)
                    continue
                if response.status_code in (500, 502, 503, 504):
                    _stats["server_errors"] += 1
                    last_error = f"{candidate_model}: {response.status_code} service unavailable"
                    _stats["last_error"] = last_error
                    _stats["last_error_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                    logger.warning("Gemini %s [%s] — cooling down and falling back", response.status_code, candidate_model)
                    _unhealthy_until[candidate_model] = time.time() + UNHEALTHY_COOLDOWN_SECONDS
                    break
                if response.status_code == 404:
                    last_error = f"model '{candidate_model}' not found"
                    _stats["last_error"] = last_error
                    _stats["last_error_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                    _unhealthy_until[candidate_model] = time.time() + UNHEALTHY_COOLDOWN_SECONDS * 10
                    break
                if response.status_code in (401, 403):
                    err = f"Gemini auth failed ({response.status_code}) — check GEMINI_API_KEY"
                    _stats["last_error"] = err
                    _stats["last_error_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                    return {"ok": False, "error": err}
                response.raise_for_status()
                text = _parse_text(response.json())
                _stats["ok"] += 1
                _stats["last_model"] = candidate_model
                _stats["last_ok_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                return {"ok": True, "text": text, "model": candidate_model}
            except requests.RequestException as exc:
                last_error = f"{candidate_model}: {str(exc)[:200]}"
                logger.warning("Gemini call failed [%s] (attempt %s): %s", candidate_model, attempt + 1, last_error)
                if attempt == MAX_RETRIES:
                    _unhealthy_until[candidate_model] = time.time() + UNHEALTHY_COOLDOWN_SECONDS
                    break
                time.sleep(delay)
                delay = min(delay * 2, 15)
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
