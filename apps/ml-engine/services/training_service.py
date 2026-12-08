import csv
import json
import shutil
from datetime import datetime
from pathlib import Path

from services import tg_storage_service
from services.processing_service import get_db_connection
from services.config import (
    TRAINING_MIN_APPROVED_FEMALE,
    TRAINING_MANIFEST_DIR,
    TRAINING_MIN_APPROVED_MALE,
    TRAINING_MIN_APPROVED_TOTAL,
    TRAINING_PREPARED_DIR,
)


def _mark_training_job_started(training_job_id: int):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE training_jobs
                SET
                    status = 'running',
                    started_at = CURRENT_TIMESTAMP,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = %s
                """,
                (training_job_id,),
            )


def _mark_training_job_completed(training_job_id: int, *, processed_samples: int, metrics: dict):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE training_jobs
                SET
                    status = 'completed',
                    processed_samples = %s,
                    metrics = %s::jsonb,
                    completed_at = CURRENT_TIMESTAMP,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = %s
                """,
                (
                    processed_samples,
                    json.dumps(metrics or {}),
                    training_job_id,
                ),
            )


def _mark_training_job_failed(training_job_id: int, *, error_message: str, metrics: dict | None = None):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE training_jobs
                SET
                    status = 'failed',
                    error_message = %s,
                    metrics = %s::jsonb,
                    completed_at = CURRENT_TIMESTAMP,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = %s
                """,
                (
                    error_message,
                    json.dumps(metrics or {}),
                    training_job_id,
                ),
            )


def _run_training_job_pipeline(*, dataset_version: str, manifest_path: str, prepared_dir: str):
    from pipeline.orchestrator import run_custom_training_pipeline
    from services.synthesis_training_service import prepare_synthesis_training_bundle
    from services.synthesis_trainer_service import run_synthesis_trainer_stub

    pipeline_result = run_custom_training_pipeline(
        dataset_version=dataset_version,
        manifest_path=manifest_path,
        prepared_dir=prepared_dir,
    )
    synthesis_bundle = prepare_synthesis_training_bundle(
        dataset_version=dataset_version,
        run_summary_path=pipeline_result["run_summary_path"],
    )
    trainer_result = run_synthesis_trainer_stub(
        dataset_version=dataset_version,
        run_summary_path=pipeline_result["run_summary_path"],
        training_dir=synthesis_bundle["training_dir"],
    )

    return {
        "pipeline_result": pipeline_result,
        "synthesis_bundle": synthesis_bundle,
        "trainer_result": trainer_result,
    }


def get_training_readiness(yt: dict | None = None):
    if yt is None:
        # every caller (job gate, manifests, summary) must see the SAME merged
        # numbers — otherwise the gate blocks on crowd-only counts
        try:
            from services import youtube_pipeline_service  # noqa: PLC0411

            yt = youtube_pipeline_service.corpus_stats()
        except Exception:
            yt = {}
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    COALESCE(COUNT(*) FILTER (WHERE s.status = 'approved'), 0) AS approved_total,
                    COALESCE(COUNT(*) FILTER (WHERE s.status = 'needs_review'), 0) AS needs_review_total,
                    COALESCE(COUNT(*) FILTER (WHERE s.status = 'rejected'), 0) AS rejected_total,
                    COALESCE(COUNT(*) FILTER (WHERE s.status = 'approved' AND u.gender = 'male'), 0) AS approved_male,
                    COALESCE(COUNT(*) FILTER (WHERE s.status = 'approved' AND u.gender = 'female'), 0) AS approved_female,
                    COALESCE(COUNT(*) FILTER (WHERE s.status = 'approved' AND u.gender NOT IN ('male', 'female')), 0) AS approved_unknown
                FROM submissions s
                JOIN users u ON u.id = s.user_id
                """
            )
            row = cur.fetchone() or {}

    approved_total = row.get("approved_total", 0)
    approved_male = row.get("approved_male", 0)
    approved_female = row.get("approved_female", 0)
    needs_review_total = row.get("needs_review_total", 0)
    rejected_total = row.get("rejected_total", 0)
    approved_unknown = row.get("approved_unknown", 0)

    # YouTube contribution: human-verified segments count toward readiness,
    # gender from the video-level label (gemini_auto or human). Unlabeled-gender
    # verified segments fill the TOTAL line only (they cannot say kişi/qadın).
    yt = yt or {}
    yt_total = int(yt.get("verified") or 0)
    yt_male = int(yt.get("verified_male") or 0)
    yt_female = int(yt.get("verified_female") or 0)
    yt_other = int(yt.get("verified_unknown") or 0) + int(yt.get("verified_unlabeled") or 0)
    contrib = {
        "crowd_total": approved_total,
        "crowd_male": approved_male,
        "crowd_female": approved_female,
        "youtube_total": yt_total,
        "youtube_male": yt_male,
        "youtube_female": yt_female,
    }
    approved_total += yt_total
    approved_male += yt_male
    approved_female += yt_female
    approved_unknown += yt_other

    missing_total = max(0, TRAINING_MIN_APPROVED_TOTAL - approved_total)
    missing_male = max(0, TRAINING_MIN_APPROVED_MALE - approved_male)
    missing_female = max(0, TRAINING_MIN_APPROVED_FEMALE - approved_female)
    ready_for_training = missing_total == 0 and missing_male == 0 and missing_female == 0

    return {
        "ready_for_training": ready_for_training,
        "approved_total": approved_total,
        "approved_male": approved_male,
        "approved_female": approved_female,
        "approved_unknown": approved_unknown,
        "needs_review_total": needs_review_total,
        "rejected_total": rejected_total,
        "thresholds": {
            "min_total": TRAINING_MIN_APPROVED_TOTAL,
            "min_male": TRAINING_MIN_APPROVED_MALE,
            "min_female": TRAINING_MIN_APPROVED_FEMALE,
        },
        "missing": {
            "total": missing_total,
            "male": missing_male,
            "female": missing_female,
        },
        "contrib": contrib,
        "message": build_readiness_message(
            ready_for_training=ready_for_training,
            missing_total=missing_total,
            missing_male=missing_male,
            missing_female=missing_female,
        ),
    }


def build_readiness_message(*, ready_for_training, missing_total, missing_male, missing_female):
    if ready_for_training:
        return "Dataset training ucun hazirdir."

    missing_parts = []
    if missing_total > 0:
        missing_parts.append(f"umumi daha {missing_total} approved numune")
    if missing_male > 0:
        missing_parts.append(f"kisi ucun daha {missing_male} approved numune")
    if missing_female > 0:
        missing_parts.append(f"qadin ucun daha {missing_female} approved numune")

    return "Training hele hazir deyil: " + ", ".join(missing_parts) + "."


def create_training_job(model_name="az_speech_base", dataset_version=None, requested_by="system"):
    readiness = get_training_readiness()
    total_samples = readiness["approved_total"]
    if total_samples <= 0:
        return {
            "status": "idle",
            "message": "No approved submissions available for training.",
            "total_samples": 0,
            "readiness": readiness,
        }
    if not readiness["ready_for_training"]:
        return {
            "status": "blocked",
            "message": readiness["message"],
            "total_samples": total_samples,
            "readiness": readiness,
        }

    version = dataset_version or f"approved_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"
    manifest = export_approved_dataset_manifest(dataset_version=version)
    if manifest["sample_count"] <= 0:
        return {
            "status": "idle",
            "message": "Approved dataset manifest could not be created.",
            "total_samples": 0,
            "readiness": readiness,
            "manifest_path": manifest["manifest_path"],
        }
    prepared = prepare_training_inputs(
        manifest_path=manifest["manifest_path"],
        dataset_version=version,
    )
    if prepared["prepared_sample_count"] <= 0:
        return {
            "status": "idle",
            "message": "Training inputs could not be prepared from approved samples.",
            "total_samples": 0,
            "readiness": readiness,
            "manifest_path": manifest["manifest_path"],
            "prepared_dir": prepared["prepared_dir"],
            "metadata_csv_path": prepared["metadata_csv_path"],
        }

    total_samples = manifest["sample_count"]
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            config = {
                "selection_status": "approved",
                "notes": "Training jobs include approved crowd submissions and human-verified YouTube segments.",
                "readiness": readiness,
                "manifest_path": manifest["manifest_path"],
                "prepared_dir": prepared["prepared_dir"],
                "metadata_csv_path": prepared["metadata_csv_path"],
                "prepared_sample_count": prepared["prepared_sample_count"],
                "skipped_sample_count": prepared["skipped_sample_count"],
                "hydrated_from_telegram_count": prepared.get("hydrated_from_telegram_count", 0),
            }

            cur.execute(
                """
                INSERT INTO training_jobs (
                    model_name,
                    dataset_version,
                    status,
                    trigger_source,
                    requested_by,
                    priority,
                    total_samples,
                    processed_samples,
                    config,
                    metrics
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb)
                RETURNING id
                """,
                (
                    model_name,
                    version,
                    "pending",
                    "manual",
                    requested_by,
                    100,
                    total_samples,
                    0,
                    json.dumps(config),
                    "{}",
                ),
            )
            created = cur.fetchone()
            training_job_id = created["id"] if created else None

    if not training_job_id:
        return {
            "status": "failed",
            "message": "Training job yaradilsa da ID alinmadi.",
            "model_name": model_name,
            "dataset_version": version,
            "total_samples": total_samples,
            "readiness": readiness,
            "manifest_path": manifest["manifest_path"],
            "prepared_dir": prepared["prepared_dir"],
            "metadata_csv_path": prepared["metadata_csv_path"],
        }

    _mark_training_job_started(training_job_id)

    try:
        execution = _run_training_job_pipeline(
            dataset_version=version,
            manifest_path=manifest["manifest_path"],
            prepared_dir=prepared["prepared_dir"],
        )
        pipeline_result = execution["pipeline_result"]
        synthesis_bundle = execution["synthesis_bundle"]
        trainer_result = execution["trainer_result"]
        processed_samples = int(trainer_result.get("sample_count") or prepared["prepared_sample_count"] or 0)
        metrics = {
            "pipeline_result": pipeline_result,
            "synthesis_bundle": synthesis_bundle,
            "trainer_result": trainer_result,
        }
        _mark_training_job_completed(
            training_job_id,
            processed_samples=processed_samples,
            metrics=metrics,
        )
        return {
            "status": "completed",
            "message": "Training job yaradildi ve trainer stub ile icra olundu.",
            "training_job_id": training_job_id,
            "model_name": model_name,
            "dataset_version": version,
            "total_samples": total_samples,
            "readiness": readiness,
            "manifest_path": manifest["manifest_path"],
            "prepared_dir": prepared["prepared_dir"],
            "metadata_csv_path": prepared["metadata_csv_path"],
            "pipeline_run_dir": pipeline_result.get("run_dir"),
            "training_dir": synthesis_bundle.get("training_dir"),
            "trainer_state_path": trainer_result.get("trainer_state_path"),
        }
    except Exception as exc:
        _mark_training_job_failed(
            training_job_id,
            error_message=str(exc),
            metrics={
                "manifest_path": manifest["manifest_path"],
                "prepared_dir": prepared["prepared_dir"],
                "metadata_csv_path": prepared["metadata_csv_path"],
            },
        )
        return {
            "status": "failed",
            "message": str(exc),
            "training_job_id": training_job_id,
            "model_name": model_name,
            "dataset_version": version,
            "total_samples": total_samples,
            "readiness": readiness,
            "manifest_path": manifest["manifest_path"],
            "prepared_dir": prepared["prepared_dir"],
            "metadata_csv_path": prepared["metadata_csv_path"],
        }
    finally:
        audio_cache_dir = Path(prepared["prepared_dir"]) / "audio_cache"
        if audio_cache_dir.exists():
            shutil.rmtree(audio_cache_dir, ignore_errors=True)


def get_approved_training_samples():
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    s.id AS submission_id,
                    s.prompt_text,
                    s.raw_path,
                    s.processed_path,
                    s.processed_file_id,
                    s.audio_url,
                    s.storage_backend,
                    s.storage_root,
                    s.created_at,
                    u.telegram_user_id,
                    u.speaker_id,
                    u.gender,
                    u.username,
                    u.first_name
                FROM submissions s
                JOIN users u ON u.id = s.user_id
                WHERE s.status = 'approved'
                ORDER BY s.id ASC
                """
            )
            rows = cur.fetchall() or []

    samples = []
    for row in rows:
        sid = row.get("submission_id")
        file_id = row.get("processed_file_id")
        samples.append(
            {
                "submission_id": sid,
                "sample_id": f"crowd:{sid}",
                "speaker_id": row.get("speaker_id"),
                "telegram_user_id": row.get("telegram_user_id"),
                "gender": row.get("gender"),
                "username": row.get("username"),
                "first_name": row.get("first_name"),
                "prompt_text": row.get("prompt_text"),
                "raw_path": row.get("raw_path"),
                "processed_path": row.get("processed_path"),
                "audio_url": row.get("audio_url"),
                "storage_backend": "telegram" if file_id else row.get("storage_backend"),
                "storage_root": row.get("storage_root"),
                "storage_file_id": file_id,
                "source_type": "crowd",
                "purpose": "tts_and_stt",
                "created_at": row.get("created_at").isoformat() if row.get("created_at") else None,
            }
        )

    try:
        from services import youtube_pipeline_service  # noqa: PLC0411

        samples.extend(youtube_pipeline_service.get_verified_training_samples())
    except Exception:
        pass

    return samples


def get_approved_training_samples_by_gender(gender: str):
    normalized_gender = (gender or "").strip().lower()
    if normalized_gender not in {"male", "female"}:
        raise ValueError("gender must be 'male' or 'female'")

    samples = get_approved_training_samples()
    return [sample for sample in samples if (sample.get("gender") or "").strip().lower() == normalized_gender]


def export_approved_dataset_manifest(dataset_version=None):
    version = dataset_version or f"approved_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"
    samples = get_approved_training_samples()
    readiness = get_training_readiness()

    TRAINING_MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = TRAINING_MANIFEST_DIR / f"{version}.json"

    manifest_payload = {
        "dataset_version": version,
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "selection_status": "approved",
        "sample_count": len(samples),
        "readiness": readiness,
        "samples": samples,
    }
    manifest_path.write_text(
        json.dumps(manifest_payload, ensure_ascii=True, indent=2),
        encoding="utf-8",
    )

    return {
        "dataset_version": version,
        "manifest_path": str(manifest_path),
        "sample_count": len(samples),
    }


def export_aggregated_gender_training_manifest(gender: str, dataset_version: str | None = None):
    normalized_gender = (gender or "").strip().lower()
    if normalized_gender not in {"male", "female"}:
        raise ValueError("gender must be 'male' or 'female'")

    samples = get_approved_training_samples_by_gender(normalized_gender)
    version = dataset_version or f"{normalized_gender}_final_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"
    readiness = get_training_readiness()

    TRAINING_MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = TRAINING_MANIFEST_DIR / f"{version}.json"

    speaker_ids = sorted({sample.get("speaker_id") for sample in samples if sample.get("speaker_id")})
    manifest_payload = {
        "dataset_version": version,
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "selection_status": "approved",
        "aggregation_target": f"{normalized_gender}_final_voice",
        "gender": normalized_gender,
        "sample_count": len(samples),
        "speaker_count": len(speaker_ids),
        "speaker_ids": speaker_ids,
        "readiness": readiness,
        "samples": samples,
    }
    manifest_path.write_text(
        json.dumps(manifest_payload, ensure_ascii=True, indent=2),
        encoding="utf-8",
    )

    return {
        "dataset_version": version,
        "manifest_path": str(manifest_path),
        "sample_count": len(samples),
        "speaker_count": len(speaker_ids),
        "gender": normalized_gender,
        "aggregation_target": f"{normalized_gender}_final_voice",
    }


def prepare_aggregated_gender_training_inputs(gender: str, dataset_version: str | None = None):
    manifest = export_aggregated_gender_training_manifest(gender=gender, dataset_version=dataset_version)
    prepared = prepare_training_inputs(
        manifest_path=manifest["manifest_path"],
        dataset_version=manifest["dataset_version"],
    )
    prepared["gender"] = manifest["gender"]
    prepared["aggregation_target"] = manifest["aggregation_target"]
    prepared["speaker_count"] = manifest["speaker_count"]
    prepared["manifest_path"] = manifest["manifest_path"]
    return prepared


def prepare_training_inputs(manifest_path=None, dataset_version=None):
    manifest_file = resolve_manifest_path(manifest_path=manifest_path, dataset_version=dataset_version)
    manifest_payload = json.loads(manifest_file.read_text(encoding="utf-8"))
    version = manifest_payload.get("dataset_version") or dataset_version or manifest_file.stem
    samples = manifest_payload.get("samples") or []

    prepared_dir = TRAINING_PREPARED_DIR / version
    prepared_dir.mkdir(parents=True, exist_ok=True)
    metadata_csv_path = prepared_dir / "metadata.csv"
    manifest_copy_path = prepared_dir / "manifest.json"
    summary_json_path = prepared_dir / "summary.json"

    prepared_count = 0
    skipped_count = 0
    hydrated_count = 0
    audio_cache_dir = prepared_dir / "audio_cache"

    with metadata_csv_path.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=[
                "submission_id",
                "sample_id",
                "speaker_id",
                "telegram_user_id",
                "gender",
                "source_type",
                "purpose",
                "text",
                "audio_path",
                "raw_path",
                "storage_backend",
                "storage_root",
                "storage_file_id",
            ],
        )
        writer.writeheader()

        for sample in samples:
            processed_path = sample.get("processed_path")
            resolved_audio_path = None
            if processed_path and Path(processed_path).exists():
                resolved_audio_path = processed_path
            elif sample.get("storage_file_id") and tg_storage_service.is_configured():
                safe_stem = str(sample.get("sample_id") or sample.get("submission_id")).replace(":", "_")
                cached_wav = audio_cache_dir / f"{safe_stem}.wav"
                try:
                    downloaded = tg_storage_service.download_file(sample["storage_file_id"], cached_wav)
                    if downloaded and downloaded.exists():
                        resolved_audio_path = str(downloaded)
                        hydrated_count += 1
                except Exception:
                    resolved_audio_path = None

            if not resolved_audio_path:
                skipped_count += 1
                continue

            writer.writerow(
                {
                    "submission_id": sample.get("submission_id"),
                    "sample_id": sample.get("sample_id") or f"crowd:{sample.get('submission_id')}",
                    "speaker_id": sample.get("speaker_id"),
                    "telegram_user_id": sample.get("telegram_user_id"),
                    "gender": sample.get("gender"),
                    "source_type": sample.get("source_type") or "crowd",
                    "purpose": sample.get("purpose") or "tts_and_stt",
                    "text": sample.get("prompt_text"),
                    "audio_path": resolved_audio_path,
                    "raw_path": sample.get("raw_path"),
                    "storage_backend": sample.get("storage_backend"),
                    "storage_root": sample.get("storage_root"),
                    "storage_file_id": sample.get("storage_file_id") or "",
                }
            )
            prepared_count += 1

    manifest_copy_path.write_text(
        json.dumps(manifest_payload, ensure_ascii=True, indent=2),
        encoding="utf-8",
    )
    summary_json_path.write_text(
        json.dumps(
            {
                "dataset_version": version,
                "source_manifest_path": str(manifest_file),
                "metadata_csv_path": str(metadata_csv_path),
                "prepared_sample_count": prepared_count,
                "skipped_sample_count": skipped_count,
                "hydrated_from_telegram_count": hydrated_count,
                "generated_at": datetime.utcnow().isoformat() + "Z",
            },
            ensure_ascii=True,
            indent=2,
        ),
        encoding="utf-8",
    )

    return {
        "dataset_version": version,
        "prepared_dir": str(prepared_dir),
        "metadata_csv_path": str(metadata_csv_path),
        "manifest_copy_path": str(manifest_copy_path),
        "summary_json_path": str(summary_json_path),
        "prepared_sample_count": prepared_count,
        "skipped_sample_count": skipped_count,
        "hydrated_from_telegram_count": hydrated_count,
    }


def resolve_manifest_path(manifest_path=None, dataset_version=None):
    if manifest_path:
        candidate = Path(manifest_path).resolve()
    elif dataset_version:
        candidate = (TRAINING_MANIFEST_DIR / f"{dataset_version}.json").resolve()
    else:
        raise ValueError("manifest_path or dataset_version is required")

    if not candidate.exists():
        raise FileNotFoundError(f"Training manifest was not found: {candidate}")
    return candidate


def list_recent_training_jobs(limit=5):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    id,
                    model_name,
                    dataset_version,
                    status,
                    trigger_source,
                    requested_by,
                    total_samples,
                    processed_samples,
                    created_at,
                    started_at,
                    completed_at
                FROM training_jobs
                ORDER BY id DESC
                LIMIT %s
                """,
                (limit,),
            )
            rows = cur.fetchall() or []

    jobs = []
    for row in rows:
        jobs.append(
            {
                "id": row.get("id"),
                "model_name": row.get("model_name"),
                "dataset_version": row.get("dataset_version"),
                "status": row.get("status"),
                "trigger_source": row.get("trigger_source"),
                "requested_by": row.get("requested_by"),
                "total_samples": row.get("total_samples", 0),
                "processed_samples": row.get("processed_samples", 0),
                "created_at": row.get("created_at").isoformat() if row.get("created_at") else None,
                "started_at": row.get("started_at").isoformat() if row.get("started_at") else None,
                "completed_at": row.get("completed_at").isoformat() if row.get("completed_at") else None,
            }
        )

    return {
        "count": len(jobs),
        "jobs": jobs,
    }
