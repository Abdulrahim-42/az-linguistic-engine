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


def create_training_job(model_name="az_speech_base", requested_by="telegram_admin"):
    try:
        response = requests.post(
            f"{ML_ENGINE_URL}/training/create-job",
            json={
                "model_name": model_name,
                "requested_by": requested_by,
            },
            timeout=900,
        )
        response.raise_for_status()
        payload = response.json()
        logger.info("Created training job: %s", payload)
        return payload
    except Exception as exc:
        logger.warning("Could not create training job: %s", exc)
        return None


def fetch_training_status(limit=5):
    try:
        response = requests.get(
            f"{ML_ENGINE_URL}/training/status",
            params={"limit": limit},
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        logger.info("Fetched training status: %s", payload)
        return payload
    except Exception as exc:
        logger.warning("Could not fetch training status: %s", exc)
        return None


def fetch_synthesis_trainer_status(dataset_version=None, training_dir=None):
    try:
        response = requests.get(
            f"{ML_ENGINE_URL}/synthesis/trainer/status",
            params={
                "dataset_version": dataset_version,
                "training_dir": training_dir,
            },
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        logger.info("Fetched synthesis trainer status: %s", payload)
        return payload
    except Exception as exc:
        logger.warning("Could not fetch synthesis trainer status: %s", exc)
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


def build_training_job_text(payload):
    if payload is None:
        return "Training job yaradılarkən ML engine ilə əlaqə qurulmadı."

    status = payload.get("status")
    readiness = payload.get("readiness") or {}

    if status == "queued":
        return (
            "Training job uğurla yaradıldı.\n\n"
            f"Job ID: {payload.get('training_job_id')}\n"
            f"Model: {payload.get('model_name')}\n"
            f"Dataset version: {payload.get('dataset_version')}\n"
            f"Approved samples: {payload.get('total_samples', 0)}"
        )

    if status == "completed":
        return (
            "Training job uğurla yaradıldı və icra olundu.\n\n"
            f"Job ID: {payload.get('training_job_id')}\n"
            f"Model: {payload.get('model_name')}\n"
            f"Dataset version: {payload.get('dataset_version')}\n"
            f"Approved samples: {payload.get('total_samples', 0)}\n"
            f"Run dir: {payload.get('pipeline_run_dir') or '-'}\n"
            f"Training dir: {payload.get('training_dir') or '-'}\n\n"
            "⚠️ Qeyd: bu SIMULYASIYADIR (stub) — real öyrənmə yoxdur, "
            "loss/metrik saxtadır. Real training = S3 mərhələsi (GPU, aylar 3–5)."
        )

    if status == "blocked":
        return (
            "Training job yaradılmadı.\n\n"
            f"Səbəb: {payload.get('message', '-')}\n"
            f"Approved total: {readiness.get('approved_total', 0)}\n"
            f"Approved kişi: {readiness.get('approved_male', 0)}\n"
            f"Approved qadın: {readiness.get('approved_female', 0)}"
        )

    if status == "idle":
        return "Training job yaradılmadı. Hələ approved nümunə yoxdur."

    if status == "failed":
        return (
            "Training job yaradıldı, amma icra zamanı xəta oldu.\n\n"
            f"Job ID: {payload.get('training_job_id')}\n"
            f"Səbəb: {payload.get('message', '-')}"
        )

    return f"Training cavabi: {status}"


def build_training_status_text(payload):
    if payload is None:
        return "Training status hazırda alınmadı. ML engine-i yoxlayın."

    jobs = payload.get("jobs") or []
    if not jobs:
        return "Hələ training job yoxdur."

    lines = ["Training Status\n"]
    for job in jobs:
        lines.append(
            (
                f"Job #{job.get('id')}\n"
                f"Model: {job.get('model_name')}\n"
                f"Status: {job.get('status')}\n"
                f"Dataset: {job.get('dataset_version')}\n"
                f"Samples: {job.get('processed_samples', 0)}/{job.get('total_samples', 0)}\n"
                f"Requested by: {job.get('requested_by') or '-'}\n"
                f"Created: {job.get('created_at') or '-'}"
            )
        )
        lines.append("")

    return "\n".join(lines).strip()


def build_synthesis_trainer_status_text(payload):
    if payload is None:
        return "Synthesis trainer status hazırda alınmadı. ML engine-i yoxlayın."

    latest_metrics = payload.get("latest_metrics") or {}
    return (
        "Synthesis Trainer Status\n\n"
        f"Dataset version: {payload.get('dataset_version')}\n"
        f"Status: {payload.get('status')}\n"
        f"Progress: {payload.get('progress_percent', 0.0)}%\n"
        f"Epoch: {payload.get('current_epoch', 0)}/{payload.get('target_epochs', 0)}\n"
        f"Batch: {payload.get('current_batch_in_epoch', 0)}/{payload.get('batches_per_epoch', 0)}\n"
        f"Global step: {payload.get('global_step', 0)}\n"
        f"Samples: {payload.get('sample_count', 0)}\n"
        f"Speakers: {payload.get('speaker_count', 0)}\n"
        f"Resume: {'Bəli' if payload.get('resumed_from_checkpoint') else 'Xeyr'}\n"
        f"Loss: {latest_metrics.get('loss', '-')}\n"
        f"Speaker consistency: {latest_metrics.get('speaker_consistency_score', '-')}\n"
        f"Pronunciation: {latest_metrics.get('pronunciation_score', '-')}\n"
        f"Prosody: {latest_metrics.get('prosody_alignment_score', '-')}\n"
        f"Updated at: {payload.get('updated_at') or '-'}"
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

def ingest_youtube(url, max_segments=150, prune_local=False):
    """Download + split a YouTube URL. Long call (video download)."""
    try:
        response = requests.post(
            f"{ML_ENGINE_URL}/youtube/ingest",
            json={"url": url, "max_segments": max_segments, "prune_local": prune_local},
            timeout=900,
        )
        response.raise_for_status()
        payload = response.json()
        logger.info("YouTube ingest: %s", {k: payload.get(k) for k in ("status", "video_id", "segments_kept")})
        return payload
    except Exception as exc:
        logger.warning("Could not ingest YouTube URL: %s", exc)
        return None


def ingest_youtube_batch(urls, max_segments=150, max_videos=10, transcribe=True, prune_local=True):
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
            timeout=3600,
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
            timeout=600,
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
