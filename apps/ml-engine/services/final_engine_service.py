import csv
import json
from datetime import datetime
from pathlib import Path

from services.config import AGGREGATED_REFERENCE_LIMIT, FINAL_ENGINES_DIR, SYNTHESIS_TRAINING_DIR


def get_final_gender_engine_state(gender: str, limit: int | None = None):
    normalized_gender = (gender or "").strip().lower()
    if normalized_gender not in {"male", "female"}:
        return {
            "engine_key": f"final_{normalized_gender or 'unknown'}_engine",
            "gender": normalized_gender or None,
            "status": "invalid_gender",
            "reference_paths": [],
            "training_dir": None,
            "dataset_version": None,
            "trainer_state_path": None,
            "training_manifest_path": None,
            "aggregated_engine_metrics_path": None,
        }

    safe_limit = max(1, int(limit or AGGREGATED_REFERENCE_LIMIT))
    manifest_state = load_final_engine_manifest(normalized_gender)
    if manifest_state and manifest_state.get("status") == "ready":
        return manifest_state

    for training_dir in sorted(SYNTHESIS_TRAINING_DIR.glob(f"{normalized_gender}_final_*"), reverse=True):
        state = build_final_gender_engine_state(training_dir=training_dir, gender=normalized_gender, limit=safe_limit)
        if state["status"] == "ready":
            return state

    return {
        "engine_key": f"final_{normalized_gender}_engine",
        "gender": normalized_gender,
        "status": "not_ready",
        "reference_paths": [],
        "training_dir": None,
        "dataset_version": None,
        "trainer_state_path": None,
        "training_manifest_path": None,
        "aggregated_engine_metrics_path": None,
    }


def finalize_gender_engine(gender: str, limit: int | None = None):
    state = get_final_gender_engine_state(gender=gender, limit=limit)
    normalized_gender = (gender or "").strip().lower()
    if normalized_gender not in {"male", "female"}:
        return state

    final_engine_dir = FINAL_ENGINES_DIR / normalized_gender
    final_engine_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = final_engine_dir / "engine_manifest.json"

    payload = {
        "engine_key": state.get("engine_key"),
        "gender": normalized_gender,
        "status": state.get("status"),
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "dataset_version": state.get("dataset_version"),
        "training_dir": state.get("training_dir"),
        "trainer_state_path": state.get("trainer_state_path"),
        "training_manifest_path": state.get("training_manifest_path"),
        "aggregated_engine_metrics_path": state.get("aggregated_engine_metrics_path"),
        "progress_percent": state.get("progress_percent"),
        "speaker_count": state.get("speaker_count"),
        "sample_count": state.get("sample_count"),
        "reference_count": len(state.get("reference_paths", [])),
        "reference_paths": state.get("reference_paths", []),
        "notes": [
            "This manifest represents the current final aggregated gender engine state.",
            "Male/Female live synthesis should prefer this finalized engine before generic aggregated references.",
        ],
    }
    manifest_path.write_text(json.dumps(payload, ensure_ascii=True, indent=2), encoding="utf-8")

    state["final_engine_manifest_path"] = str(manifest_path)
    return state


def evaluate_final_gender_engine(gender: str, limit: int | None = None):
    state = get_final_gender_engine_state(gender=gender, limit=limit)
    normalized_gender = (gender or "").strip().lower()
    if normalized_gender not in {"male", "female"}:
        return {
            "engine_key": state.get("engine_key"),
            "gender": normalized_gender or None,
            "status": state.get("status"),
            "ready_for_deploy": False,
            "readiness_level": "invalid",
            "engine_score": 0.0,
            "risks": ["Gender is invalid for final engine evaluation."],
            "recommendations": ["Use male or female as the final engine target."],
        }

    training_manifest = load_json_path(state.get("training_manifest_path"))
    trainer_state = load_json_path(state.get("trainer_state_path"))
    aggregated_metrics = load_json_path(state.get("aggregated_engine_metrics_path"))

    speaker_summary = training_manifest.get("speaker_summary", []) if training_manifest else []
    speaker_counts = [int(item.get("sample_count", 0) or 0) for item in speaker_summary]
    total_samples = int(state.get("sample_count") or training_manifest.get("sample_count") or 0) if training_manifest else int(state.get("sample_count") or 0)
    speaker_count = int(state.get("speaker_count") or training_manifest.get("speaker_count") or 0) if training_manifest else int(state.get("speaker_count") or 0)
    reference_count = len(state.get("reference_paths", []))

    latest_metrics = aggregated_metrics.get("latest_metrics", {}) if aggregated_metrics else {}
    speaker_training_metrics = aggregated_metrics.get("speaker_training_metrics", {}) if aggregated_metrics else {}

    sample_score = min(total_samples / 50.0, 1.0)
    speaker_count_score = min(speaker_count / 5.0, 1.0)
    reference_score = min(reference_count / max(AGGREGATED_REFERENCE_LIMIT, 1), 1.0)
    speaker_balance_score = calculate_speaker_balance_score(speaker_counts)
    consistency_score = float(latest_metrics.get("speaker_consistency_score", 0.0) or 0.0)
    pronunciation_score = float(latest_metrics.get("pronunciation_score", 0.0) or 0.0)
    prosody_score = float(latest_metrics.get("prosody_alignment_score", 0.0) or 0.0)
    loss_value = float(latest_metrics.get("loss", 1.0) or 1.0)
    loss_score = max(0.0, min(1.0, 1.0 - loss_value))
    avg_stability_score = calculate_average_stability_score(speaker_training_metrics)

    engine_score = round(
        (
            (0.20 * sample_score)
            + (0.10 * speaker_count_score)
            + (0.15 * reference_score)
            + (0.10 * speaker_balance_score)
            + (0.15 * consistency_score)
            + (0.10 * pronunciation_score)
            + (0.08 * prosody_score)
            + (0.07 * loss_score)
            + (0.05 * avg_stability_score)
        ),
        4,
    )

    readiness_level = determine_readiness_level(engine_score)
    ready_for_deploy = state.get("status") == "ready" and engine_score >= 0.6
    risks = build_engine_risks(
        total_samples=total_samples,
        speaker_count=speaker_count,
        reference_count=reference_count,
        speaker_balance_score=speaker_balance_score,
        avg_stability_score=avg_stability_score,
        latest_metrics=latest_metrics,
    )
    recommendations = build_engine_recommendations(
        total_samples=total_samples,
        speaker_count=speaker_count,
        reference_count=reference_count,
        readiness_level=readiness_level,
    )

    evaluation_payload = {
        "engine_key": state.get("engine_key"),
        "gender": normalized_gender,
        "status": state.get("status"),
        "ready_for_deploy": ready_for_deploy,
        "readiness_level": readiness_level,
        "engine_score": engine_score,
        "dataset_version": state.get("dataset_version"),
        "training_dir": state.get("training_dir"),
        "final_engine_manifest_path": state.get("final_engine_manifest_path"),
        "reference_count": reference_count,
        "sample_count": total_samples,
        "speaker_count": speaker_count,
        "score_breakdown": {
            "sample_score": round(sample_score, 4),
            "speaker_count_score": round(speaker_count_score, 4),
            "reference_score": round(reference_score, 4),
            "speaker_balance_score": round(speaker_balance_score, 4),
            "consistency_score": round(consistency_score, 4),
            "pronunciation_score": round(pronunciation_score, 4),
            "prosody_score": round(prosody_score, 4),
            "loss_score": round(loss_score, 4),
            "avg_stability_score": round(avg_stability_score, 4),
        },
        "latest_metrics": latest_metrics,
        "speaker_training_metrics": speaker_training_metrics,
        "risks": risks,
        "recommendations": recommendations,
        "evaluated_at": datetime.utcnow().isoformat() + "Z",
    }

    final_engine_dir = FINAL_ENGINES_DIR / normalized_gender
    final_engine_dir.mkdir(parents=True, exist_ok=True)
    evaluation_path = final_engine_dir / "evaluation.json"
    evaluation_path.write_text(json.dumps(evaluation_payload, ensure_ascii=True, indent=2), encoding="utf-8")
    evaluation_payload["evaluation_path"] = str(evaluation_path)
    return evaluation_payload


def load_final_engine_manifest(gender: str):
    normalized_gender = (gender or "").strip().lower()
    if normalized_gender not in {"male", "female"}:
        return None

    manifest_path = FINAL_ENGINES_DIR / normalized_gender / "engine_manifest.json"
    if not manifest_path.exists():
        return None

    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    references = []
    for item in payload.get("reference_paths", []):
        if item and Path(item).exists():
            references.append(item)

    payload["reference_paths"] = references
    payload["final_engine_manifest_path"] = str(manifest_path)
    if payload.get("status") == "ready" and not references:
        payload["status"] = "missing_references"
    return payload


def load_json_path(path_value):
    if not path_value:
        return {}
    path = Path(path_value)
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def build_final_gender_engine_state(training_dir: Path, gender: str, limit: int):
    train_config_path = training_dir / "train_config.json"
    training_manifest_path = training_dir / "training_manifest.json"
    trainer_state_path = training_dir / "trainer_state.json"
    aggregated_engine_metrics_path = training_dir / "aggregated_engine_metrics.json"

    if not train_config_path.exists() or not training_manifest_path.exists() or not trainer_state_path.exists():
        return {
            "engine_key": f"final_{gender}_engine",
            "gender": gender,
            "status": "missing_artifacts",
            "reference_paths": [],
            "training_dir": str(training_dir),
            "dataset_version": training_dir.name,
            "trainer_state_path": str(trainer_state_path),
            "training_manifest_path": str(training_manifest_path),
            "aggregated_engine_metrics_path": (
                str(aggregated_engine_metrics_path) if aggregated_engine_metrics_path.exists() else None
            ),
        }

    train_config = json.loads(train_config_path.read_text(encoding="utf-8"))
    trainer_state = json.loads(trainer_state_path.read_text(encoding="utf-8"))
    if train_config.get("training_objective") != "aggregated_azerbaijani_gender_voice":
        return {
            "engine_key": f"final_{gender}_engine",
            "gender": gender,
            "status": "wrong_objective",
            "reference_paths": [],
            "training_dir": str(training_dir),
            "dataset_version": train_config.get("dataset_version") or training_dir.name,
            "trainer_state_path": str(trainer_state_path),
            "training_manifest_path": str(training_manifest_path),
            "aggregated_engine_metrics_path": (
                str(aggregated_engine_metrics_path) if aggregated_engine_metrics_path.exists() else None
            ),
        }

    if (train_config.get("gender") or "").strip().lower() != gender:
        return {
            "engine_key": f"final_{gender}_engine",
            "gender": gender,
            "status": "wrong_gender",
            "reference_paths": [],
            "training_dir": str(training_dir),
            "dataset_version": train_config.get("dataset_version") or training_dir.name,
            "trainer_state_path": str(trainer_state_path),
            "training_manifest_path": str(training_manifest_path),
            "aggregated_engine_metrics_path": (
                str(aggregated_engine_metrics_path) if aggregated_engine_metrics_path.exists() else None
            ),
        }

    if trainer_state.get("status") != "completed":
        return {
            "engine_key": f"final_{gender}_engine",
            "gender": gender,
            "status": "trainer_incomplete",
            "reference_paths": [],
            "training_dir": str(training_dir),
            "dataset_version": train_config.get("dataset_version") or training_dir.name,
            "trainer_state_path": str(trainer_state_path),
            "training_manifest_path": str(training_manifest_path),
            "aggregated_engine_metrics_path": (
                str(aggregated_engine_metrics_path) if aggregated_engine_metrics_path.exists() else None
            ),
        }

    reference_paths = load_final_engine_reference_paths(training_manifest_path=training_manifest_path, limit=limit)
    if not reference_paths:
        return {
            "engine_key": f"final_{gender}_engine",
            "gender": gender,
            "status": "missing_references",
            "reference_paths": [],
            "training_dir": str(training_dir),
            "dataset_version": train_config.get("dataset_version") or training_dir.name,
            "trainer_state_path": str(trainer_state_path),
            "training_manifest_path": str(training_manifest_path),
            "aggregated_engine_metrics_path": (
                str(aggregated_engine_metrics_path) if aggregated_engine_metrics_path.exists() else None
            ),
        }

    return {
        "engine_key": f"final_{gender}_engine",
        "gender": gender,
        "status": "ready",
        "reference_paths": reference_paths,
        "training_dir": str(training_dir),
        "dataset_version": train_config.get("dataset_version") or training_dir.name,
        "trainer_state_path": str(trainer_state_path),
        "training_manifest_path": str(training_manifest_path),
        "aggregated_engine_metrics_path": (
            str(aggregated_engine_metrics_path) if aggregated_engine_metrics_path.exists() else None
        ),
        "progress_percent": trainer_state.get("progress_percent", 0.0),
        "speaker_count": trainer_state.get("speaker_count", 0),
        "sample_count": trainer_state.get("sample_count", 0),
    }


def load_final_engine_reference_paths(training_manifest_path: Path, limit: int):
    training_manifest = json.loads(training_manifest_path.read_text(encoding="utf-8"))
    metadata_csv_path = training_manifest.get("prepared_metadata_csv_path")
    if not metadata_csv_path:
        return []

    metadata_path = Path(metadata_csv_path)
    if not metadata_path.exists():
        return []

    references = []
    seen_speakers = set()
    with metadata_path.open("r", encoding="utf-8", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        for row in reader:
            audio_path = row.get("audio_path")
            speaker_id = row.get("speaker_id") or "unknown"
            if not audio_path:
                continue
            path = Path(audio_path)
            if not path.exists():
                continue
            if speaker_id in seen_speakers and len(references) >= limit:
                continue
            references.append(str(path))
            seen_speakers.add(speaker_id)
            if len(references) >= limit:
                break

    return references


def calculate_speaker_balance_score(speaker_counts: list[int]):
    if not speaker_counts:
        return 0.0
    total = sum(speaker_counts)
    if total <= 0:
        return 0.0
    dominant_ratio = max(speaker_counts) / total
    return max(0.0, min(1.0, 1.0 - (dominant_ratio - 0.5)))


def calculate_average_stability_score(speaker_training_metrics: dict):
    if not speaker_training_metrics:
        return 0.0
    values = [
        float(item.get("stability_score", 0.0) or 0.0)
        for item in speaker_training_metrics.values()
    ]
    return sum(values) / max(len(values), 1)


def determine_readiness_level(engine_score: float):
    if engine_score >= 0.8:
        return "strong"
    if engine_score >= 0.6:
        return "usable"
    if engine_score >= 0.4:
        return "early"
    return "weak"


def build_engine_risks(*, total_samples, speaker_count, reference_count, speaker_balance_score, avg_stability_score, latest_metrics):
    risks = []
    if total_samples < 20:
        risks.append("Approved sample pool is still small for a final aggregated engine.")
    if speaker_count < 3:
        risks.append("Speaker diversity is low; the final male voice may overfit to a narrow voice pattern.")
    if reference_count < 3:
        risks.append("Reference coverage is limited for live synthesis.")
    if speaker_balance_score < 0.45:
        risks.append("Speaker balance is weak; one dominant speaker is shaping the output too strongly.")
    if avg_stability_score < 0.55:
        risks.append("Trainer stability is still moderate; the engine is usable but not yet robust.")
    if float(latest_metrics.get("pronunciation_score", 0.0) or 0.0) < 0.6:
        risks.append("Pronunciation quality still needs improvement before production-scale usage.")
    return risks


def build_engine_recommendations(*, total_samples, speaker_count, reference_count, readiness_level):
    recommendations = []
    if total_samples < 30:
        recommendations.append("Collect more approved male samples before university-wide rollout.")
    if speaker_count < 4:
        recommendations.append("Increase male speaker diversity to make the aggregated engine less speaker-biased.")
    if reference_count < AGGREGATED_REFERENCE_LIMIT:
        recommendations.append("Refresh the final reference set after new approved samples arrive.")
    if readiness_level in {"early", "weak"}:
        recommendations.append("Use the current male engine as a pilot version and continue evaluation before broad production use.")
    else:
        recommendations.append("Proceed to deployment-readiness checks and server migration planning for the male engine.")
    return recommendations
