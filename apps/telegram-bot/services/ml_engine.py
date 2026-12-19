import logging
import os

import requests

from services.config import ML_ENGINE_URL


logger = logging.getLogger(__name__)


def trigger_processing_job(submission_id):
    try:
        response = requests.post(
            f"{ML_ENGINE_URL}/jobs/process-next",
            params={"submission_id": submission_id},
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        logger.info("Triggered processing job: %s", payload)
        return payload
    except Exception as exc:
        logger.warning("Could not trigger processing job automatically: %s", exc)
        return None


def fetch_training_readiness():
    try:
        response = requests.get(
            f"{ML_ENGINE_URL}/training/readiness",
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        logger.info("Fetched training readiness: %s", payload)
        return payload
    except Exception as exc:
        logger.warning("Could not fetch training readiness: %s", exc)
        return None


def fetch_system_monitor():
    try:
        response = requests.get(f"{ML_ENGINE_URL}/api/monitor", timeout=15)
        response.raise_for_status()
        return response.json()
    except Exception as exc:
        logger.warning("Could not fetch system monitor: %s", exc)
        return None


def export_colab_parquet(purpose_filter=None, dataset_version=None, val_ratio=0.1, test_ratio=0.1):
    try:
        body = {
            "dataset_version": dataset_version,
            "purpose_filter": purpose_filter,
            "val_ratio": val_ratio,
            "test_ratio": test_ratio,
        }
        response = requests.post(
            f"{ML_ENGINE_URL}/dataset/export-parquet",
            json=body,
            timeout=120,
        )
        response.raise_for_status()
        payload = response.json()
        logger.info("Exported Colab Parquet splits: %s", payload)
        return payload
    except Exception as exc:
        logger.warning("Could not export Colab Parquet splits: %s", exc)
        return None


def build_training_readiness_text(payload):
    if payload is None:
        return "Dataset summary hazırda alınmadı. ML engine-i yoxlayın."

    thresholds = payload.get("thresholds", {})
    missing = payload.get("missing", {})
    contrib = payload.get("contrib") or {}
    ready_text = "Bəli" if payload.get("ready_for_training") else "Xeyr"

    def crowd_yt(crowd_key, yt_key):
        if not contrib:
            return ""
        return f" (crowd {contrib.get(crowd_key, 0)} + YouTube {contrib.get(yt_key, 0)})"

    lines = [
        "Dataset Summary\n",
        f"Training hazirdir: {ready_text}",
        f"Approved total: {payload.get('approved_total', 0)} / {thresholds.get('min_total', 0)}"
        + crowd_yt("crowd_total", "youtube_total"),
        f"Approved kişi: {payload.get('approved_male', 0)} / {thresholds.get('min_male', 0)}"
        + crowd_yt("crowd_male", "youtube_male"),
        f"Approved qadın: {payload.get('approved_female', 0)} / {thresholds.get('min_female', 0)}"
        + crowd_yt("crowd_female", "youtube_female"),
        f"Approved unknown: {payload.get('approved_unknown', 0)}",
        f"Needs review: {payload.get('needs_review_total', 0)}",
        f"Rejected: {payload.get('rejected_total', 0)}",
        f"Çatışmayan total: {missing.get('total', 0)}",
        f"Çatışmayan kişi: {missing.get('male', 0)}",
        f"Çatışmayan qadın: {missing.get('female', 0)}",
    ]

    yt = payload.get("youtube")
    if yt:
        minutes = round((yt.get("verified_seconds") or 0) / 60, 1)
        lines += [
            "",
            "— YouTube korpusu (readiness-ə daxil) —",
            f"Videolar: {yt.get('videos', 0)} (cins təyinsiz: {yt.get('unlabeled_videos', 0)})",
            f"Segment: {yt.get('segments', 0)}",
            f"Verified: {yt.get('verified', 0)} (~{minutes} dəq)",
            f"Cins: Kişi {yt.get('verified_male', 0)} • Qadın {yt.get('verified_female', 0)}"
            f" • Naməlum {yt.get('verified_unknown', 0)} • Təyinsiz {yt.get('verified_unlabeled', 0)}",
            f"Unverified: {yt.get('unverified', 0)}",
            f"Rejected: {yt.get('rejected', 0)}",
            f"Transkript yoxdur: {yt.get('no_text', 0)}",
        ]

    lines += ["", f"Qeyd: {payload.get('message', '-')}"]
    return "\n".join(lines)


def build_system_monitor_text(payload):
    if payload is None:
        return "System Monitor məlumatı alınmadı. ML engine-i yoxlayın."

    sys_info = payload.get("system") or {}
    gem = payload.get("gemini") or {}
    gstats = gem.get("stats") or {}
    tot = payload.get("youtube_totals") or {}
    cooldowns = gem.get("cooldowns_seconds") or {}
    videos = payload.get("videos") or []

    cd_str = ", ".join(f"{m} ({s}s)" for m, s in cooldowns.items()) if cooldowns else "yoxdur"
    lines = [
        "AzLingo 1.0 — System Monitor\n",
        f"Server RAM: {sys_info.get('ram_used_mb', 0)}/{sys_info.get('ram_total_mb', 0)} MB ({sys_info.get('ram_percent', 0)}%)",
        f"Swap: {sys_info.get('swap_used_mb', 0)}/{sys_info.get('swap_total_mb', 0)} MB | Disk boş: {sys_info.get('disk_free_gb', 0)} GB",
        "",
        "Gemini API:",
        f"• Model: {gstats.get('last_model') or gem.get('primary_model', '-')}",
        f"• Uğurlu: {gstats.get('ok', 0)} | 429 Limit: {gstats.get('rate_limited_429', 0)} | Xəta: {gstats.get('server_errors', 0)}",
        f"• Cooldown: {cd_str}",
        f"• Son xəta: {gstats.get('last_error') or 'yoxdur'}",
        "",
        f"YouTube Korpus ({tot.get('minutes', 0)} dəq | {tot.get('transcribed', 0)}/{tot.get('kept_segments', 0)} TX | {tot.get('verified_human', 0)} təsdiqli):",
    ]
    for v in videos[:8]:
        lines.append(
            f"• {v.get('video_id')} [{v.get('speaker_gender')}]: "
            f"TX {v.get('transcribed')}/{v.get('kept')}, Təsdiq {v.get('verified_human')}"
        )
    return "\n".join(lines)


def build_colab_export_text(payload):
    if payload is None:
        return "Colab Parquet export alınmadı. ML engine-i yoxlayın."

    if int(payload.get("total_samples") or 0) <= 0:
        return "Hələ verified nümunə yoxdur — əvvəl `Transkript Yoxla` ilə seqmentləri təsdiqləyin."

    splits = payload.get("splits") or {}
    train_info = splits.get("train") or {}
    val_info = splits.get("val") or {}
    test_info = splits.get("test") or {}
    total_sec = float(payload.get("total_seconds") or 0.0)

    return (
        "Colab Dataset Export Hazırdır (Polars Parquet)\n\n"
        f"Versiya: {payload.get('dataset_version', '-')}\n"
        f"Ümumi nümunə: {payload.get('total_samples', 0)} ({round(total_sec / 60.0, 2)} dəq)\n"
        f"• train: {train_info.get('samples', 0)} sətir ({train_info.get('seconds', 0)} san)\n"
        f"• val: {val_info.get('samples', 0)} sətir ({val_info.get('seconds', 0)} san)\n"
        f"• test: {test_info.get('samples', 0)} sətir ({test_info.get('seconds', 0)} san)\n"
        f"Qovluq: {payload.get('output_dir') or '-'}\n\n"
        "Növbəti addım: Google Colab-da `run/colab_train_azlingo.ipynb` açın, "
        "bu Parquet fayllarını + Telegram saxlancdan səsləri çəkib real Whisper STT / VITS TTS öyrədin."
    )


def build_processing_feedback(payload):
    if payload is None:
        return (
            "Səs qəbul edildi, amma emal nəticəsini indi ala bilmədim. "
            "Nümunə sistemdə qaldı."
        )

    status = payload.get("status")
    if status == "completed":
        submission_status = payload.get("submission_status")
        review_reason = payload.get("review_reason")
        duration = payload.get("duration_seconds")
        if submission_status == "approved":
            if duration is None:
                return "Səs uğurla emal olundu və training üçün təsdiqləndi."
            return f"Səs uğurla emal olundu və training üçün təsdiqləndi. Müddət: {duration} saniyə."
        if submission_status == "needs_review":
            return (
                "Səs saxlanıldı, amma training-dən əvvəl manual review lazımdır. "
                f"Səbəb: {review_reason or 'keyfiyyət yoxlanışı'}"
            )
        if submission_status == "rejected":
            return (
                "Səs training üçün uyğun sayılmadı. "
                f"Səbəb: {review_reason or 'keyfiyyət problemi'}"
            )
        if duration is None:
            return "Səs uğurla emal olundu."
        return f"Səs uğurla emal olundu. Müddət: {duration} saniyə."

    if status == "failed":
        error = payload.get("error", "").lower()
        if "too short" in error:
            return "Səs çox qısa oldu. Zəhmət olmasa eyni cümləni tam oxuyub yenidən göndərin."
        if "too long" in error:
            return "Səs çox uzun oldu. Zəhmət olmasa yalnız göstərilən cümləni oxuyun."
        if "too low" in error or "silent" in error:
            return "Səs səviyyəsi çox aşağıdır. Zəhmət olmasa mikrofona yaxın və daha aydın danışın."
        if "mono" in error:
            return "Səs formatı uyğun deyil. Zəhmət olmasa adi Telegram voice kimi yenidən göndərin."
        if "clipped" in error or "distorted" in error:
            return "Səsdə pozulma var. Zəhmət olmasa sakit mühitdə yenidən yazın."
        if "sample rate" in error:
            return "Səs keyfiyyəti uyğun deyil. Zəhmət olmasa yenidən göndərin."
        if "too little voiced speech" in error:
            return "Göndərilən səsdə kifayət qədər aydın danışıq yoxdur. Zəhmət olmasa cümləni normal şəkildə oxuyun."
        if "not recognized as human speech" in error:
            return "Göndərilən səs insan danışığı kimi tanınmadı. Zəhmət olmasa cümləni normal səslə oxuyun."
        if "too noisy" in error or "non-speech" in error or "noise-like" in error:
            return "Göndərilən səs danışıq kimi görünmür. Zəhmət olmasa yalnız cümləni normal səslə oxuyun."
        return "Səs emal olunmadı. Zəhmət olmasa eyni cümləni yenidən göndərin."

    if status == "idle":
        return "Səs qəbul edildi və emal növbəsinə düşdü."

    return "Səs qəbul edildi."


# --- YouTube + Gemini client (owner-approved exception: sovereignty §8) ---

def ingest_youtube(url, max_segments=0, prune_local=True):
    """Download + split a YouTube URL. Long call (video download)."""
    try:
        response = requests.post(
            f"{ML_ENGINE_URL}/youtube/ingest",
            json={"url": url, "max_segments": max_segments, "prune_local": prune_local},
            timeout=3600,
        )
        response.raise_for_status()
        payload = response.json()
        logger.info("YouTube ingest: %s", {k: payload.get(k) for k in ("status", "video_id", "segments_kept")})
        return payload
    except Exception as exc:
        logger.warning("Could not ingest YouTube URL: %s", exc)
        return None


def ingest_youtube_batch(urls, max_segments=0, max_videos=10, transcribe=True, prune_local=True):
    """Expand playlists/channels/multiple URLs and ingest into Telegram storage."""
    try:
        response = requests.post(
            f"{ML_ENGINE_URL}/youtube/ingest-batch",
            json={
                "urls": urls,
                "max_segments": max_segments,
                "max_videos": max_videos,
                "transcribe": transcribe,
                "prune_local": prune_local,
            },
            timeout=3600,
        )
        response.raise_for_status()
        payload = response.json()
        logger.info("YouTube batch ingest: %s", {k: payload.get(k) for k in ("status", "ingested", "segments_kept")})
        return payload
    except Exception as exc:
        logger.warning("Could not batch ingest YouTube URLs: %s", exc)
        return None


def transcribe_youtube(video_id):
    """Gemini-transcribe all kept segments of an ingested video (candidate text)."""
    try:
        response = requests.post(
            f"{ML_ENGINE_URL}/youtube/transcribe",
            json={"video_id": video_id},
            timeout=10800,
        )
        response.raise_for_status()
        payload = response.json()
        logger.info("YouTube transcribe: %s", payload)
        return payload
    except Exception as exc:
        logger.warning("Could not transcribe YouTube video: %s", exc)
        return None


def upload_voice_transcription(path):
    """Send a local audio file to the engine for Gemini transcription."""
    try:
        with open(path, "rb") as handle:
            response = requests.post(
                f"{ML_ENGINE_URL}/transcribe/upload",
                files={"file": (os.path.basename(path), handle, "audio/wav")},
                timeout=180,
            )
        response.raise_for_status()
        payload = response.json()
        logger.info("Voice transcription for %s: status=%s", path, payload.get("status"))
        return payload
    except Exception as exc:
        logger.warning("Could not transcribe voice %s: %s", path, exc)
        return None


def fetch_pending_transcripts():
    """Segments still waiting for human transcript verification (sovereignty §8)."""
    try:
        response = requests.get(
            f"{ML_ENGINE_URL}/youtube/transcripts/pending",
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        logger.info("Fetched pending transcripts: total=%s", payload.get("total"))
        return payload
    except Exception as exc:
        logger.warning("Could not fetch pending transcripts: %s", exc)
        return None


def verify_transcript(video_id, path, action):
    """Human verify one transcript: action = approve | reject."""
    try:
        response = requests.post(
            f"{ML_ENGINE_URL}/youtube/transcripts/verify",
            json={"video_id": video_id, "path": path, "action": action},
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        logger.info("Transcript %s for %s: status=%s", action, path, payload.get("status"))
        return payload
    except Exception as exc:
        logger.warning("Could not verify transcript %s: %s", path, exc)
        return None


def verify_youtube_video_bulk(video_id):
    """Bulk-approve all transcribed segments of a video."""
    try:
        response = requests.post(
            f"{ML_ENGINE_URL}/youtube/transcripts/verify-video",
            json={"video_id": video_id},
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        logger.info("Bulk verified video %s: %s", video_id, payload)
        return payload
    except Exception as exc:
        logger.warning("Could not bulk verify video %s: %s", video_id, exc)
        return None


def delete_youtube_video(video_id):
    """Permanently delete one ingested video (Telegram channel audio + metadata)."""
    try:
        response = requests.post(
            f"{ML_ENGINE_URL}/youtube/videos/delete",
            json={"video_id": video_id},
            timeout=300,
        )
        response.raise_for_status()
        payload = response.json()
        logger.info("Deleted video %s: %s", video_id, payload)
        return payload
    except Exception as exc:
        logger.warning("Could not delete video %s: %s", video_id, exc)
        return None


def remove_youtube_flagged(video_id):
    """Remove only a video's QC-flagged segments (audio + metadata), keep the good ones."""
    try:
        response = requests.post(
            f"{ML_ENGINE_URL}/youtube/videos/remove-flagged",
            json={"video_id": video_id},
            timeout=300,
        )
        response.raise_for_status()
        payload = response.json()
        logger.info("Removed flagged segments for video %s: %s", video_id, payload)
        return payload
    except Exception as exc:
        logger.warning("Could not remove flagged segments for video %s: %s", video_id, exc)
        return None


def fetch_qc_sample(n=20):
    """Fetch N random verified_machine clips (audio file_id + stored text) for a QC spot-check."""
    try:
        response = requests.get(
            f"{ML_ENGINE_URL}/youtube/qc-sample",
            params={"n": n},
            timeout=60,
        )
        response.raise_for_status()
        return response.json()
    except Exception as exc:
        logger.warning("Could not fetch QC sample: %s", exc)
        return None


def edit_transcript(video_id, path, text):
    """Human edit + verify one transcript."""
    try:
        response = requests.post(
            f"{ML_ENGINE_URL}/youtube/transcripts/edit",
            json={"video_id": video_id, "path": path, "text": text},
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        logger.info("Transcript edited for %s: status=%s", path, payload.get("status"))
        return payload
    except Exception as exc:
        logger.warning("Could not edit transcript %s: %s", path, exc)
        return None


def auto_label_gender(video_id=None):
    """Gemini auto-labels speaker gender for unlabeled videos (or one video)."""
    try:
        response = requests.post(
            f"{ML_ENGINE_URL}/youtube/gender/autolabel",
            json={"video_id": video_id},
            timeout=120,
        )
        response.raise_for_status()
        payload = response.json()
        logger.info("Auto gender label: attempted=%s labeled=%s", payload.get("attempted"), payload.get("labeled"))
        return payload
    except Exception as exc:
        logger.warning("Could not auto-label gender: %s", exc)
        return None


def set_video_gender(video_id, gender):
    """Manual gender decision: gender = male | female | unknown."""
    try:
        response = requests.post(
            f"{ML_ENGINE_URL}/youtube/videos/gender",
            json={"video_id": video_id, "gender": gender},
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        logger.info("Set video gender %s=%s: %s", video_id, gender, payload.get("status"))
        return payload
    except Exception as exc:
        logger.warning("Could not set video gender %s: %s", video_id, exc)
        return None


def fetch_all_videos():
    """Fetch all ingested YouTube videos with gender, purpose, and progress."""
    try:
        response = requests.get(f"{ML_ENGINE_URL}/youtube/videos", timeout=30)
        response.raise_for_status()
        return response.json()
    except Exception as exc:
        logger.warning("Could not fetch all videos: %s", exc)
        return None


def set_video_purpose(video_id, purpose):
    """Set video training purpose: stt_only | tts_and_stt."""
    try:
        response = requests.post(
            f"{ML_ENGINE_URL}/youtube/videos/purpose",
            json={"video_id": video_id, "purpose": purpose},
            timeout=30,
        )
        response.raise_for_status()
        return response.json()
    except Exception as exc:
        logger.warning("Could not set video purpose %s: %s", video_id, exc)
        return None


def fetch_unlabeled_videos():
    """Videos with kept segments but no speaker_gender decision yet."""
    try:
        response = requests.get(
            f"{ML_ENGINE_URL}/youtube/videos/unlabeled",
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        logger.info("Fetched unlabeled videos: %s", len(payload.get("videos") or []))
        return payload
    except Exception as exc:
        logger.warning("Could not fetch unlabeled videos: %s", exc)
        return None


def fetch_random_clip(video_id):
    """Random kept segment of a video (for the listen button)."""
    try:
        response = requests.get(
            f"{ML_ENGINE_URL}/youtube/videos/{video_id}/random-clip",
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        logger.info("Random clip for %s: status=%s", video_id, payload.get("status"))
        return payload
    except Exception as exc:
        logger.warning("Could not fetch random clip %s: %s", video_id, exc)
        return None


def run_stt_check(video_id):
    """Random clip → local sovereign Whisper → transcript (STT test button)."""
    try:
        response = requests.post(
            f"{ML_ENGINE_URL}/youtube/stt-check",
            json={"video_id": video_id},
            timeout=180,
        )
        response.raise_for_status()
        payload = response.json()
        logger.info("STT check for %s: status=%s", video_id, payload.get("status"))
        return payload
    except Exception as exc:
        logger.warning("Could not run STT check %s: %s", video_id, exc)
        return None


def build_youtube_ingest_text(payload):
    if payload is None:
        return "YouTube ingest alınmadı. ML engine-i yoxlayın."
    if payload.get("status") != "ok":
        return f"YouTube ingest uğursuz oldu.\nSəbəb: {payload.get('error') or 'naməlum'}"

    title = (payload.get("title") or "-")[:80]
    lines = [
        "YouTube ingest tamamlandı.\n",
        f"Video: {title}",
        f"Video ID: {payload.get('video_id')}",
        f"Saxlanan segment: {payload.get('segments_kept', 0)}/{payload.get('segments_total', 0)}",
    ]
    if payload.get("storage_enabled"):
        lines.append(
            f"Kanalə yüklənən: {payload.get('uploaded', 0)}"
            + (f" (əvvəlkindən: {payload.get('already_stored', 0)})" if payload.get("already_stored") else "")
            + (f" — uğursuz: {payload.get('upload_failed', 0)}" if payload.get("upload_failed") else "")
        )
        lines.append("Məlumat Telegram saxlanc kanalında təhlükəsizdir ✓")
    elif payload.get("note"):
        lines.append(f"Qeyd: {payload['note']}")
    lines.append(f"Provenance: {os.path.basename(payload.get('provenance') or '-')}")
    return "\n".join(lines)


def build_youtube_transcribe_text(payload):
    if payload is None:
        return "Transkripsiya alınmadı. ML engine-i yoxlayın."
    if payload.get("status") == "not_configured":
        return (
            "Gemini konfiquriya olunmayıb.\n"
            f"Səbəb: {payload.get('error')}\n\n"
            "https://aistudio.google.com/apikey ünvanından açar alıb "
            "`.env` faylına GEMINI_API_KEY yazın."
        )
    if payload.get("status") != "ok":
        return f"Transkripsiya uğursuz oldu.\nSəbəb: {payload.get('error') or 'naməlum'}"

    if payload.get("total", 0) == 0:
        return payload.get("message") or "Bütün artıq transkripsiya olunmuş segmentlər var."

    return (
        "Gemini transkripsiya tamamlandı (yoxlanılmamış namizəd mətn).\n\n"
        f"Video: {(payload.get('title') or '-')[:60]}\n"
        f"Transkripsiya: {payload.get('transcribed', 0)}/{payload.get('total', 0)}\n"
        f"Uğursuz: {payload.get('failed', 0)}\n\n"
        "Qeyd: mətnlər human verify-dən keçənə qədər training ground truth sayılmır (sovereignty §8)."
    )
