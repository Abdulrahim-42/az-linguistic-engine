import logging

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
            timeout=30,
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
    ready_text = "Bəli" if payload.get("ready_for_training") else "Xeyr"

    return (
        "Dataset Summary\n\n"
        f"Training hazirdir: {ready_text}\n"
        f"Approved total: {payload.get('approved_total', 0)} / {thresholds.get('min_total', 0)}\n"
        f"Approved kişi: {payload.get('approved_male', 0)} / {thresholds.get('min_male', 0)}\n"
        f"Approved qadın: {payload.get('approved_female', 0)} / {thresholds.get('min_female', 0)}\n"
        f"Approved unknown: {payload.get('approved_unknown', 0)}\n"
        f"Needs review: {payload.get('needs_review_total', 0)}\n"
        f"Rejected: {payload.get('rejected_total', 0)}\n"
        f"Çatışmayan total: {missing.get('total', 0)}\n"
        f"Çatışmayan kişi: {missing.get('male', 0)}\n"
        f"Çatışmayan qadın: {missing.get('female', 0)}\n\n"
        f"Qeyd: {payload.get('message', '-')}"
    )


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
            f"Training dir: {payload.get('training_dir') or '-'}"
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
