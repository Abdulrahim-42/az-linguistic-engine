import json
from datetime import datetime
from pathlib import Path

from pipeline.dataset_loader import load_prepared_dataset
from pipeline.feature_builder import build_sample_features
from pipeline.speaker_profile_builder import build_speaker_profiles
from services.config import TRAINING_RUNS_DIR
from services.profile_memory_service import build_voice_profile_memory
from services.training_service import prepare_training_inputs


def run_custom_training_pipeline(dataset_version=None, manifest_path=None, prepared_dir=None):
    if not prepared_dir:
        prepared = prepare_training_inputs(
            manifest_path=manifest_path,
            dataset_version=dataset_version,
        )
        prepared_dir = prepared["prepared_dir"]
        dataset_version = prepared["dataset_version"]
    else:
        prepared = None

    dataset = load_prepared_dataset(prepared_dir)
    feature_rows = [build_sample_features(row) for row in dataset["rows"]]
    speaker_profiles = build_speaker_profiles(feature_rows)

    version = dataset_version or Path(prepared_dir).name
    run_dir = TRAINING_RUNS_DIR / version
    run_dir.mkdir(parents=True, exist_ok=True)

    features_path = run_dir / "sample_features.json"
    speaker_profiles_path = run_dir / "speaker_profiles.json"
    run_summary_path = run_dir / "run_summary.json"

    features_path.write_text(json.dumps(feature_rows, ensure_ascii=True, indent=2), encoding="utf-8")
    speaker_profiles_path.write_text(json.dumps(speaker_profiles, ensure_ascii=True, indent=2), encoding="utf-8")
    profile_memory = build_voice_profile_memory(
        dataset_version=version,
        run_dir=str(run_dir),
        speaker_profiles=speaker_profiles,
        speaker_profiles_artifact=str(speaker_profiles_path),
    )

    run_summary = {
        "dataset_version": version,
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "prepared_dir": prepared_dir,
        "sample_count": len(feature_rows),
        "speaker_count": len(speaker_profiles),
        "feature_artifact": str(features_path),
        "speaker_profiles_artifact": str(speaker_profiles_path),
        "voice_profile_memory_path": profile_memory["memory_path"],
        "source_manifest_path": dataset.get("manifest_path"),
        "source_summary_path": dataset.get("summary_path"),
        "prepared_metadata_csv_path": dataset.get("metadata_csv_path"),
        "preparation": prepared,
    }
    run_summary_path.write_text(json.dumps(run_summary, ensure_ascii=True, indent=2), encoding="utf-8")

    return {
        "dataset_version": version,
        "run_dir": str(run_dir),
        "sample_count": len(feature_rows),
        "speaker_count": len(speaker_profiles),
        "feature_artifact": str(features_path),
        "speaker_profiles_artifact": str(speaker_profiles_path),
        "voice_profile_memory_path": profile_memory["memory_path"],
        "run_summary_path": str(run_summary_path),
    }
