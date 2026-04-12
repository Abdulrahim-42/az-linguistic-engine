import csv
import json
from datetime import datetime
from pathlib import Path

from services.config import SYNTHESIS_STUB_BATCH_SIZE, SYNTHESIS_STUB_EPOCHS, SYNTHESIS_TRAINING_DIR
from services.training_service import prepare_aggregated_gender_training_inputs


def prepare_synthesis_training_bundle(dataset_version=None, run_summary_path=None):
    run_summary = load_run_summary(dataset_version=dataset_version, run_summary_path=run_summary_path)
    dataset_version = run_summary["dataset_version"]

    training_dir = SYNTHESIS_TRAINING_DIR / dataset_version
    checkpoints_dir = training_dir / "checkpoints"
    checkpoints_dir.mkdir(parents=True, exist_ok=True)

    speaker_profiles_path = Path(run_summary["speaker_profiles_artifact"])
    voice_profile_memory_path = Path(run_summary["voice_profile_memory_path"])
    prepared_metadata_csv_path = Path(run_summary["prepared_metadata_csv_path"])
    feature_artifact_path = Path(run_summary["feature_artifact"])

    speaker_profiles = json.loads(speaker_profiles_path.read_text(encoding="utf-8"))
    voice_profile_memory = json.loads(voice_profile_memory_path.read_text(encoding="utf-8"))
    prepared_rows = load_prepared_rows(prepared_metadata_csv_path)
    feature_rows = json.loads(feature_artifact_path.read_text(encoding="utf-8")) if feature_artifact_path.exists() else []

    speaker_map = {
        profile["profile_key"]: {
            "speaker_id": profile.get("speaker_id"),
            "gender": profile.get("gender"),
            "sample_count": profile.get("sample_count", 0),
            "avg_duration_seconds": profile.get("avg_duration_seconds", 0.0),
            "avg_rms_amplitude": profile.get("avg_rms_amplitude", 0.0),
        }
        for profile in voice_profile_memory.get("profiles", [])
    }
    speaker_summary = build_speaker_summary(prepared_rows)
    batch_plan = build_batch_plan(
        prepared_rows=prepared_rows,
        feature_rows=feature_rows,
        batch_size=SYNTHESIS_STUB_BATCH_SIZE,
        target_epochs=SYNTHESIS_STUB_EPOCHS,
    )

    training_manifest = {
        "dataset_version": dataset_version,
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "prepared_metadata_csv_path": str(prepared_metadata_csv_path),
        "feature_artifact_path": str(feature_artifact_path),
        "speaker_profiles_artifact": str(speaker_profiles_path),
        "voice_profile_memory_path": str(voice_profile_memory_path),
        "sample_count": run_summary.get("sample_count", 0),
        "speaker_count": run_summary.get("speaker_count", 0),
        "profile_keys": list(speaker_map.keys()),
        "speaker_summary": speaker_summary,
        "batch_plan_summary": batch_plan["summary"],
    }

    train_config = {
        "dataset_version": dataset_version,
        "training_objective": "speaker_conditioned_azerbaijani_tts",
        "input_metadata_csv": str(prepared_metadata_csv_path),
        "checkpoint_dir": str(checkpoints_dir),
        "speaker_profile_keys": list(speaker_map.keys()),
        "speaker_count": len(speaker_map),
        "sample_count": run_summary.get("sample_count", 0),
        "batch_size": SYNTHESIS_STUB_BATCH_SIZE,
        "target_epochs": SYNTHESIS_STUB_EPOCHS,
        "planned_batches_per_epoch": batch_plan["summary"]["batches_per_epoch"],
        "planned_total_steps": batch_plan["summary"]["total_batches"],
        "notes": [
            "This is the custom synthesis training skeleton.",
            "Replace placeholder trainer with the real Azerbaijani voice engine trainer.",
            "Use approved samples only.",
        ],
    }

    training_manifest_path = training_dir / "training_manifest.json"
    speaker_map_path = training_dir / "speaker_map.json"
    train_config_path = training_dir / "train_config.json"
    batch_plan_path = training_dir / "batch_plan.json"

    training_manifest_path.write_text(
        json.dumps(training_manifest, ensure_ascii=True, indent=2),
        encoding="utf-8",
    )
    speaker_map_path.write_text(
        json.dumps(speaker_map, ensure_ascii=True, indent=2),
        encoding="utf-8",
    )
    train_config_path.write_text(
        json.dumps(train_config, ensure_ascii=True, indent=2),
        encoding="utf-8",
    )
    batch_plan_path.write_text(
        json.dumps(batch_plan, ensure_ascii=True, indent=2),
        encoding="utf-8",
    )

    return {
        "dataset_version": dataset_version,
        "training_dir": str(training_dir),
        "checkpoints_dir": str(checkpoints_dir),
        "training_manifest_path": str(training_manifest_path),
        "speaker_map_path": str(speaker_map_path),
        "train_config_path": str(train_config_path),
        "batch_plan_path": str(batch_plan_path),
        "speaker_count": len(speaker_map),
        "sample_count": run_summary.get("sample_count", 0),
    }


def prepare_aggregated_synthesis_training_bundle(gender: str, dataset_version: str | None = None):
    prepared = prepare_aggregated_gender_training_inputs(gender=gender, dataset_version=dataset_version)
    metadata_csv_path = Path(prepared["metadata_csv_path"])
    prepared_rows = load_prepared_rows(metadata_csv_path)
    speaker_summary = build_speaker_summary(prepared_rows)
    batch_plan = build_batch_plan(
        prepared_rows=prepared_rows,
        feature_rows=[],
        batch_size=SYNTHESIS_STUB_BATCH_SIZE,
        target_epochs=SYNTHESIS_STUB_EPOCHS,
    )

    dataset_version = prepared["dataset_version"]
    training_dir = SYNTHESIS_TRAINING_DIR / dataset_version
    checkpoints_dir = training_dir / "checkpoints"
    checkpoints_dir.mkdir(parents=True, exist_ok=True)

    aggregation_target = prepared["aggregation_target"]
    speaker_map = {
        item["speaker_id"]: {
            "speaker_id": item["speaker_id"],
            "gender": item.get("gender"),
            "sample_count": item.get("sample_count", 0),
            "avg_text_length": item.get("avg_text_length", 0.0),
        }
        for item in speaker_summary
    }

    training_manifest = {
        "dataset_version": dataset_version,
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "aggregation_target": aggregation_target,
        "gender": prepared["gender"],
        "prepared_metadata_csv_path": str(metadata_csv_path),
        "source_manifest_path": prepared["manifest_path"],
        "sample_count": prepared["prepared_sample_count"],
        "speaker_count": prepared["speaker_count"],
        "speaker_summary": speaker_summary,
        "batch_plan_summary": batch_plan["summary"],
    }

    train_config = {
        "dataset_version": dataset_version,
        "aggregation_target": aggregation_target,
        "training_objective": "aggregated_azerbaijani_gender_voice",
        "gender": prepared["gender"],
        "input_metadata_csv": str(metadata_csv_path),
        "checkpoint_dir": str(checkpoints_dir),
        "speaker_count": prepared["speaker_count"],
        "sample_count": prepared["prepared_sample_count"],
        "batch_size": SYNTHESIS_STUB_BATCH_SIZE,
        "target_epochs": SYNTHESIS_STUB_EPOCHS,
        "planned_batches_per_epoch": batch_plan["summary"]["batches_per_epoch"],
        "planned_total_steps": batch_plan["summary"]["total_batches"],
        "notes": [
            "This bundle is for final aggregated gender voice training.",
            "Use same-gender approved samples only.",
            "Current stage is male/female final engine preparation.",
        ],
    }

    training_manifest_path = training_dir / "training_manifest.json"
    speaker_map_path = training_dir / "speaker_map.json"
    train_config_path = training_dir / "train_config.json"
    batch_plan_path = training_dir / "batch_plan.json"

    training_manifest_path.write_text(
        json.dumps(training_manifest, ensure_ascii=True, indent=2),
        encoding="utf-8",
    )
    speaker_map_path.write_text(
        json.dumps(speaker_map, ensure_ascii=True, indent=2),
        encoding="utf-8",
    )
    train_config_path.write_text(
        json.dumps(train_config, ensure_ascii=True, indent=2),
        encoding="utf-8",
    )
    batch_plan_path.write_text(
        json.dumps(batch_plan, ensure_ascii=True, indent=2),
        encoding="utf-8",
    )

    return {
        "dataset_version": dataset_version,
        "training_dir": str(training_dir),
        "checkpoints_dir": str(checkpoints_dir),
        "training_manifest_path": str(training_manifest_path),
        "speaker_map_path": str(speaker_map_path),
        "train_config_path": str(train_config_path),
        "batch_plan_path": str(batch_plan_path),
        "speaker_count": prepared["speaker_count"],
        "sample_count": prepared["prepared_sample_count"],
    }


def load_run_summary(dataset_version=None, run_summary_path=None):
    if run_summary_path:
        summary_path = Path(run_summary_path).resolve()
    elif dataset_version:
        summary_path = (SYNTHESIS_TRAINING_DIR.parent / "training-runs" / dataset_version / "run_summary.json").resolve()
    else:
        raise ValueError("dataset_version or run_summary_path is required")

    if not summary_path.exists():
        raise FileNotFoundError(f"Pipeline run summary was not found: {summary_path}")

    return json.loads(summary_path.read_text(encoding="utf-8"))


def load_prepared_rows(metadata_csv_path: Path):
    rows = []
    with metadata_csv_path.open("r", encoding="utf-8", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        for row in reader:
            text = row.get("text") or ""
            rows.append(
                {
                    "submission_id": int(row.get("submission_id") or 0),
                    "speaker_id": row.get("speaker_id") or "unknown_speaker",
                    "telegram_user_id": row.get("telegram_user_id"),
                    "gender": row.get("gender") or "unknown",
                    "text": text,
                    "text_length": len(text.strip()),
                    "audio_path": row.get("audio_path"),
                }
            )
    return rows


def build_speaker_summary(prepared_rows):
    speakers = {}
    for row in prepared_rows:
        speaker_id = row["speaker_id"]
        speaker = speakers.setdefault(
            speaker_id,
            {
                "speaker_id": speaker_id,
                "gender": row.get("gender") or "unknown",
                "sample_count": 0,
                "avg_text_length": 0.0,
            },
        )
        speaker["sample_count"] += 1
        speaker["avg_text_length"] += row.get("text_length", 0)

    summary = []
    for speaker in speakers.values():
        count = max(speaker["sample_count"], 1)
        summary.append(
            {
                "speaker_id": speaker["speaker_id"],
                "gender": speaker["gender"],
                "sample_count": speaker["sample_count"],
                "avg_text_length": round(speaker["avg_text_length"] / count, 2),
            }
        )

    summary.sort(key=lambda item: (-item["sample_count"], item["speaker_id"]))
    return summary


def build_batch_plan(*, prepared_rows, feature_rows, batch_size, target_epochs):
    speakers = {}
    for row in prepared_rows:
        speakers.setdefault(row["speaker_id"], []).append(row)
    features_by_submission_id = {
        int(row.get("submission_id") or 0): row
        for row in feature_rows
    }

    sorted_speaker_ids = sorted(
        speakers.keys(),
        key=lambda speaker_id: (-len(speakers[speaker_id]), speaker_id),
    )
    batches = []
    summary = {
        "speaker_count": len(sorted_speaker_ids),
        "sample_count": len(prepared_rows),
        "batch_size": batch_size,
        "target_epochs": target_epochs,
        "batches_per_epoch": 0,
        "total_batches": 0,
    }

    if not sorted_speaker_ids:
        return {"summary": summary, "batches": []}

    for epoch in range(1, target_epochs + 1):
        speaker_positions = {speaker_id: 0 for speaker_id in sorted_speaker_ids}
        epoch_batches = []
        while True:
            batch_rows = []
            used_speakers = set()
            while len(batch_rows) < batch_size:
                progress_made = False
                for speaker_id in sorted_speaker_ids:
                    if speaker_id in used_speakers:
                        continue
                    speaker_rows = speakers[speaker_id]
                    position = speaker_positions[speaker_id]
                    if position >= len(speaker_rows):
                        continue
                    batch_rows.append(speaker_rows[position])
                    speaker_positions[speaker_id] = position + 1
                    used_speakers.add(speaker_id)
                    progress_made = True
                    if len(batch_rows) >= batch_size:
                        break
                if not progress_made:
                    break

            if not batch_rows:
                break

            text_lengths = [row.get("text_length", 0) for row in batch_rows]
            batch_features = [
                features_by_submission_id.get(row["submission_id"], {})
                for row in batch_rows
            ]
            unique_speaker_count = len({row["speaker_id"] for row in batch_rows})
            dominant_gender = max(
                {gender: sum(1 for row in batch_rows if row.get("gender") == gender) for gender in {row.get("gender") or "unknown" for row in batch_rows}}.items(),
                key=lambda item: item[1],
            )[0]
            duration_values = [float(item.get("duration_seconds", 0.0) or 0.0) for item in batch_features]
            rms_values = [float(item.get("rms_amplitude", 0.0) or 0.0) for item in batch_features]
            token_values = [float(item.get("token_count", 0.0) or 0.0) for item in batch_features]
            phoneme_values = [float(item.get("phoneme_count", 0.0) or 0.0) for item in batch_features]
            suffix_values = [float(item.get("suffix_count", 0.0) or 0.0) for item in batch_features]
            batch_index = len(epoch_batches) + 1
            epoch_batches.append(
                {
                    "epoch": epoch,
                    "batch_in_epoch": batch_index,
                    "sample_count": len(batch_rows),
                    "submission_ids": [row["submission_id"] for row in batch_rows],
                    "speaker_ids": sorted({row["speaker_id"] for row in batch_rows}),
                    "unique_speaker_count": unique_speaker_count,
                    "dominant_gender": dominant_gender,
                    "avg_text_length": round(sum(text_lengths) / max(len(text_lengths), 1), 2),
                    "speaker_balance_score": round(unique_speaker_count / max(len(batch_rows), 1), 4),
                    "avg_duration_seconds": round(sum(duration_values) / max(len(duration_values), 1), 4),
                    "avg_rms_amplitude": round(sum(rms_values) / max(len(rms_values), 1), 6),
                    "avg_token_count": round(sum(token_values) / max(len(token_values), 1), 2),
                    "avg_phoneme_count": round(sum(phoneme_values) / max(len(phoneme_values), 1), 2),
                    "avg_suffix_count": round(sum(suffix_values) / max(len(suffix_values), 1), 2),
                }
            )

        batches.extend(epoch_batches)
        if epoch == 1:
            summary["batches_per_epoch"] = len(epoch_batches)

    summary["total_batches"] = len(batches)
    return {
        "summary": summary,
        "batches": batches,
    }
