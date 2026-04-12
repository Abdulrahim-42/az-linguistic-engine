import json
from datetime import datetime
from pathlib import Path

from services.config import (
    AGGREGATED_REFERENCE_LIMIT,
    AGGREGATED_REFERENCE_MANIFEST_DIR,
    VOICE_PROFILE_MEMORY_DIR,
)
from services.processing_service import get_db_connection


def build_voice_profile_memory(dataset_version: str, run_dir: str, speaker_profiles: list[dict], speaker_profiles_artifact: str):
    memory_dir = VOICE_PROFILE_MEMORY_DIR / dataset_version
    memory_dir.mkdir(parents=True, exist_ok=True)
    memory_path = memory_dir / "voice_profile_memory.json"

    profiles = []
    for speaker in speaker_profiles:
        profile_key = f"learned_{speaker['speaker_id']}"
        label = f"Learned {speaker['speaker_id']}"
        entry = {
            "profile_key": profile_key,
            "label": label,
            "gender": speaker.get("gender") or "unknown",
            "source_type": "learned",
            "speaker_id": speaker.get("speaker_id"),
            "dataset_version": dataset_version,
            "run_dir": run_dir,
            "speaker_profiles_artifact": speaker_profiles_artifact,
            "sample_count": speaker.get("sample_count", 0),
            "total_duration_seconds": speaker.get("total_duration_seconds", 0.0),
            "avg_duration_seconds": speaker.get("avg_duration_seconds", 0.0),
            "avg_rms_amplitude": speaker.get("avg_rms_amplitude", 0.0),
            "avg_peak_amplitude": speaker.get("avg_peak_amplitude", 0.0),
            "avg_token_count": speaker.get("avg_token_count", 0.0),
            "avg_phoneme_count": speaker.get("avg_phoneme_count", 0.0),
            "avg_syllable_count": speaker.get("avg_syllable_count", 0.0),
            "avg_suffix_count": speaker.get("avg_suffix_count", 0.0),
        }
        profiles.append(entry)
        upsert_speaker_profile(entry)

    memory_payload = {
        "dataset_version": dataset_version,
        "profile_count": len(profiles),
        "profiles": profiles,
    }
    memory_path.write_text(
        json.dumps(memory_payload, ensure_ascii=True, indent=2),
        encoding="utf-8",
    )
    return {
        "dataset_version": dataset_version,
        "memory_dir": str(memory_dir),
        "memory_path": str(memory_path),
        "profile_count": len(profiles),
    }


def upsert_speaker_profile(profile: dict):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO speaker_profiles (
                    profile_key,
                    label,
                    gender,
                    source_type,
                    speaker_id,
                    is_active
                )
                VALUES (%s, %s, %s, %s, %s, TRUE)
                ON CONFLICT (profile_key)
                DO UPDATE SET
                    label = EXCLUDED.label,
                    gender = EXCLUDED.gender,
                    source_type = EXCLUDED.source_type,
                    speaker_id = EXCLUDED.speaker_id,
                    is_active = TRUE
                RETURNING id, profile_key
                """,
                (
                    profile["profile_key"],
                    profile["label"],
                    profile["gender"],
                    profile["source_type"],
                    profile["speaker_id"],
                ),
            )
            return cur.fetchone()


def get_learned_profile(profile_key: str):
    if not profile_key or not profile_key.startswith("learned_"):
        return None

    if not VOICE_PROFILE_MEMORY_DIR.exists():
        return None

    for memory_file in sorted(VOICE_PROFILE_MEMORY_DIR.glob("*/voice_profile_memory.json"), reverse=True):
        payload = json.loads(memory_file.read_text(encoding="utf-8"))
        for profile in payload.get("profiles", []):
            if profile.get("profile_key") == profile_key:
                return profile
    return None


def get_learned_profile_reference_audio(profile_key: str):
    profile = get_learned_profile(profile_key)
    if not profile:
        return None

    speaker_id = profile.get("speaker_id")
    if not speaker_id:
        return None

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    s.processed_path,
                    s.created_at
                FROM submissions s
                JOIN users u ON u.id = s.user_id
                WHERE u.speaker_id = %s
                  AND s.status = 'approved'
                  AND s.processed_path IS NOT NULL
                ORDER BY s.created_at DESC, s.id DESC
                LIMIT 1
                """,
                (speaker_id,),
            )
            row = cur.fetchone()

    if not row:
        return None

    processed_path = row.get("processed_path")
    if not processed_path:
        return None
    path = Path(processed_path)
    if not path.exists():
        return None
    return str(path)


def get_aggregated_gender_reference_audio(gender: str):
    references = get_aggregated_gender_reference_audios(gender)
    if not references:
        return None
    return references[0]


def get_aggregated_gender_reference_audios(gender: str, limit: int | None = None):
    manifest_references = load_aggregated_reference_manifest(gender)
    if manifest_references:
        return manifest_references[: (limit or AGGREGATED_REFERENCE_LIMIT)]

    manifest = build_aggregated_reference_manifest(gender, limit=limit)
    return manifest.get("references", [])


def query_aggregated_gender_reference_rows(gender: str, limit: int | None = None):
    if not gender:
        return [], None

    normalized_gender = gender.strip().lower()
    if normalized_gender not in {"male", "female"}:
        return [], None

    safe_limit = limit or AGGREGATED_REFERENCE_LIMIT

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    u.speaker_id,
                    s.processed_path,
                    s.created_at
                FROM submissions s
                JOIN users u ON u.id = s.user_id
                WHERE u.gender = %s
                  AND s.status = 'approved'
                  AND s.processed_path IS NOT NULL
                ORDER BY s.created_at DESC, s.id DESC
                LIMIT %s
                """,
                (normalized_gender, safe_limit * 3),
            )
            rows = cur.fetchall()

    return rows, normalized_gender


def build_aggregated_reference_manifest(gender: str, limit: int | None = None):
    rows, normalized_gender = query_aggregated_gender_reference_rows(gender, limit=limit)
    if not normalized_gender:
        return {
            "gender": gender,
            "reference_count": 0,
            "references": [],
            "manifest_path": None,
        }

    if not rows:
        return {
            "gender": normalized_gender,
            "reference_count": 0,
            "references": [],
            "manifest_path": None,
        }

    safe_limit = limit or AGGREGATED_REFERENCE_LIMIT
    references = []
    manifest_items = []
    seen_speakers = set()
    for row in rows:
        speaker_id = row.get("speaker_id")
        processed_path = row.get("processed_path")
        if not processed_path:
            continue
        path = Path(processed_path)
        if not path.exists():
            continue
        # Prefer diversity across speakers before taking duplicate samples.
        if speaker_id and speaker_id in seen_speakers and len(rows) > safe_limit:
            continue
        resolved_path = str(path)
        references.append(resolved_path)
        manifest_items.append(
            {
                "speaker_id": speaker_id,
                "processed_path": resolved_path,
                "created_at": row.get("created_at").isoformat() if row.get("created_at") else None,
            }
        )
        if speaker_id:
            seen_speakers.add(speaker_id)
        if len(references) >= safe_limit:
            break

    if not references:
        for row in rows:
            speaker_id = row.get("speaker_id")
            processed_path = row.get("processed_path")
            if not processed_path:
                continue
            path = Path(processed_path)
            if not path.exists():
                continue
            resolved_path = str(path)
            references.append(resolved_path)
            manifest_items.append(
                {
                    "speaker_id": speaker_id,
                    "processed_path": resolved_path,
                    "created_at": row.get("created_at").isoformat() if row.get("created_at") else None,
                }
            )
            if len(references) >= safe_limit:
                break

    AGGREGATED_REFERENCE_MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = AGGREGATED_REFERENCE_MANIFEST_DIR / f"{normalized_gender}.json"
    payload = {
        "gender": normalized_gender,
        "reference_count": len(references),
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "selection_limit": safe_limit,
        "references": manifest_items,
    }
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=True, indent=2),
        encoding="utf-8",
    )
    return {
        "gender": normalized_gender,
        "reference_count": len(references),
        "references": references,
        "manifest_path": str(manifest_path),
    }


def load_aggregated_reference_manifest(gender: str):
    if not gender:
        return []
    normalized_gender = gender.strip().lower()
    if normalized_gender not in {"male", "female"}:
        return []

    manifest_path = AGGREGATED_REFERENCE_MANIFEST_DIR / f"{normalized_gender}.json"
    if not manifest_path.exists():
        return []

    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    references = []
    for item in payload.get("references", []):
        processed_path = item.get("processed_path")
        if not processed_path:
            continue
        path = Path(processed_path)
        if path.exists():
            references.append(str(path))
    return references


def list_learned_profiles():
    if not VOICE_PROFILE_MEMORY_DIR.exists():
        return []

    latest_profiles = {}
    for memory_file in sorted(VOICE_PROFILE_MEMORY_DIR.glob("*/voice_profile_memory.json"), reverse=True):
        payload = json.loads(memory_file.read_text(encoding="utf-8"))
        for profile in payload.get("profiles", []):
            profile_key = profile.get("profile_key")
            if profile_key and profile_key not in latest_profiles:
                latest_profiles[profile_key] = profile

    profiles = list(latest_profiles.values())
    profiles.sort(
        key=lambda item: (
            -(item.get("trainer_metrics", {}) or {}).get("stability_score", 0.0),
            item.get("gender") or "",
            item.get("speaker_id") or "",
        )
    )
    return profiles


def apply_trainer_metrics_to_profile_memory(dataset_version: str, training_dir: str, speaker_metrics: dict):
    if not dataset_version:
        raise ValueError("dataset_version is required")

    memory_path = VOICE_PROFILE_MEMORY_DIR / dataset_version / "voice_profile_memory.json"
    if not memory_path.exists():
        raise FileNotFoundError(f"voice_profile_memory.json was not found: {memory_path}")

    payload = json.loads(memory_path.read_text(encoding="utf-8"))
    updated_at = datetime.utcnow().isoformat() + "Z"

    for profile in payload.get("profiles", []):
        speaker_id = profile.get("speaker_id")
        metrics = speaker_metrics.get(speaker_id) or {}
        profile["trainer_metrics"] = metrics
        profile["learning_status"] = "trained" if metrics else "profile_only"
        profile["training_dir"] = str(Path(training_dir).resolve())
        profile["last_trained_at"] = updated_at if metrics else profile.get("last_trained_at")

    payload["trainer_metrics_updated_at"] = updated_at
    memory_path.write_text(
        json.dumps(payload, ensure_ascii=True, indent=2),
        encoding="utf-8",
    )

    return {
        "memory_path": str(memory_path),
        "updated_at": updated_at,
        "profile_count": len(payload.get("profiles", [])),
    }
