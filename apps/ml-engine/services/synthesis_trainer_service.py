import json
from datetime import datetime
from pathlib import Path

from services.config import SYNTHESIS_STUB_BATCH_SIZE, SYNTHESIS_STUB_EPOCHS, SYNTHESIS_STUB_INITIAL_LOSS
from services.profile_memory_service import apply_trainer_metrics_to_profile_memory
from services.synthesis_training_service import prepare_synthesis_training_bundle


def run_synthesis_trainer_stub(dataset_version=None, run_summary_path=None, training_dir=None):
    bundle = resolve_or_prepare_bundle(
        dataset_version=dataset_version,
        run_summary_path=run_summary_path,
        training_dir=training_dir,
    )
    train_config_path = Path(bundle["train_config_path"])
    training_dir_path = Path(bundle["training_dir"])
    checkpoints_dir = Path(bundle["checkpoints_dir"])

    train_config = json.loads(train_config_path.read_text(encoding="utf-8"))
    started_at = datetime.utcnow().isoformat() + "Z"
    sample_count = int(bundle["sample_count"])
    batch_size = max(1, int(train_config.get("batch_size") or SYNTHESIS_STUB_BATCH_SIZE))
    target_epochs = max(1, int(train_config.get("target_epochs") or SYNTHESIS_STUB_EPOCHS))

    batch_plan = load_batch_plan(bundle.get("batch_plan_path"))
    planned_batches = list(batch_plan.get("batches", []))
    batch_plan_summary = batch_plan.get("summary", {})
    batches_by_epoch = build_batches_by_epoch(
        planned_batches,
        target_epochs=target_epochs,
        fallback_batches_per_epoch=max(1, int(train_config.get("planned_batches_per_epoch") or 1)),
    )

    epoch_progress = build_epoch_progress(batches_by_epoch, target_epochs=target_epochs)
    batches_per_epoch = max((item["planned_batches"] for item in epoch_progress), default=1)
    total_planned_steps = sum(item["planned_batches"] for item in epoch_progress) or 1

    trainer_state_path = training_dir_path / "trainer_state.json"
    checkpoint_state_path = checkpoints_dir / "checkpoint_state.json"
    trainer_registry_path = training_dir_path / "trainer_registry.json"
    resumed_from_checkpoint = checkpoint_state_path.exists() and trainer_state_path.exists()

    existing_trainer_state = {}
    existing_checkpoint_state = {}
    if resumed_from_checkpoint:
        existing_trainer_state = json.loads(trainer_state_path.read_text(encoding="utf-8"))
        existing_checkpoint_state = json.loads(checkpoint_state_path.read_text(encoding="utf-8"))

    previous_global_step = int(existing_checkpoint_state.get("global_step", 0) or 0)
    previous_epoch = int(existing_checkpoint_state.get("epoch", 0) or 0)
    previous_batch_in_epoch = int(existing_checkpoint_state.get("batch_in_epoch", 0) or 0)

    progress_history = list(existing_trainer_state.get("progress_history", []))
    simulated_new_steps = []
    total_completed_steps = previous_global_step
    epoch_metrics = []
    latest_metrics = existing_trainer_state.get("latest_metrics", {})

    if total_completed_steps < total_planned_steps:
        for global_step in range(previous_global_step + 1, total_planned_steps + 1):
            batch_entry = get_batch_entry_for_step(
                global_step=global_step,
                planned_batches=planned_batches,
                batches_by_epoch=batches_by_epoch,
                batch_size=batch_size,
                sample_count=sample_count,
            )
            progress_percent = round((global_step / total_planned_steps) * 100.0, 2)
            metrics = build_stub_metrics(
                global_step=global_step,
                total_planned_steps=total_planned_steps,
                epoch=batch_entry["epoch"],
                target_epochs=target_epochs,
                batch_entry=batch_entry,
                batch_size=batch_size,
            )
            progress_item = {
                "epoch": batch_entry["epoch"],
                "batch_in_epoch": batch_entry["batch_in_epoch"],
                "global_step": global_step,
                "progress_percent": progress_percent,
                "status": "simulated",
                "batch_profile": build_batch_profile(batch_entry),
                "metrics": metrics,
            }
            progress_history.append(progress_item)
            simulated_new_steps.append(progress_item)
            latest_metrics = metrics

        total_completed_steps = total_planned_steps

    speaker_training_metrics = build_speaker_training_metrics(progress_history)

    for epoch_item in epoch_progress:
        if total_completed_steps >= epoch_item["end_global_step"]:
            epoch_item["status"] = "simulated_completed"
        elif total_completed_steps > epoch_item["start_global_step"]:
            epoch_item["status"] = "simulated_in_progress"
        else:
            epoch_item["status"] = "planned"

        epoch_end_step = min(epoch_item["end_global_step"], total_completed_steps)
        if epoch_end_step > epoch_item["start_global_step"]:
            epoch_batch_entry = get_batch_entry_for_step(
                global_step=epoch_end_step,
                planned_batches=planned_batches,
                batches_by_epoch=batches_by_epoch,
                batch_size=batch_size,
                sample_count=sample_count,
            )
            epoch_metrics.append(
                {
                    "epoch": epoch_item["epoch"],
                    "metrics": build_stub_metrics(
                        global_step=epoch_end_step,
                        total_planned_steps=total_planned_steps,
                        epoch=epoch_item["epoch"],
                        target_epochs=target_epochs,
                        batch_entry=epoch_batch_entry,
                        batch_size=batch_size,
                    ),
                }
            )

    current_batch_entry = (
        get_batch_entry_for_step(
            global_step=total_completed_steps,
            planned_batches=planned_batches,
            batches_by_epoch=batches_by_epoch,
            batch_size=batch_size,
            sample_count=sample_count,
        )
        if total_completed_steps > 0
        else None
    )
    current_epoch = current_batch_entry["epoch"] if current_batch_entry else 0
    current_batch_in_epoch = current_batch_entry["batch_in_epoch"] if current_batch_entry else 0
    progress_percent = round((total_completed_steps / total_planned_steps) * 100.0, 2) if total_planned_steps else 0.0
    finished_at = datetime.utcnow().isoformat() + "Z"

    trainer_state = {
        "dataset_version": bundle["dataset_version"],
        "trainer_type": "custom_azerbaijani_tts_stub",
        "status": "completed",
        "started_at": started_at,
        "completed_at": finished_at,
        "resumed_from_checkpoint": resumed_from_checkpoint,
        "previous_global_step": previous_global_step,
        "previous_epoch": previous_epoch,
        "previous_batch_in_epoch": previous_batch_in_epoch,
        "speaker_count": bundle["speaker_count"],
        "sample_count": sample_count,
        "checkpoint_dir": str(checkpoints_dir),
        "train_config_path": str(train_config_path),
        "batch_plan_path": bundle.get("batch_plan_path"),
        "batch_size": batch_size,
        "target_epochs": target_epochs,
        "batches_per_epoch": batches_per_epoch,
        "total_planned_steps": total_planned_steps,
        "batch_plan_summary": batch_plan_summary,
        "current_epoch": current_epoch,
        "current_batch_in_epoch": current_batch_in_epoch,
        "global_step": total_completed_steps,
        "progress_percent": progress_percent,
        "epoch_progress": epoch_progress,
        "progress_history": progress_history,
        "simulated_new_steps": len(simulated_new_steps),
        "epoch_metrics": epoch_metrics,
        "speaker_training_metrics": speaker_training_metrics,
        "latest_metrics": latest_metrics,
        "notes": [
            "Trainer progress now uses prepared dataset and speaker-aware batch planning.",
            "Replace stub stages with the real Azerbaijani TTS trainer loop.",
            "Use speaker-conditioned batches from the prepared metadata.csv.",
        ],
    }

    checkpoint_state = {
        "dataset_version": bundle["dataset_version"],
        "checkpoint_step": 0,
        "global_step": total_completed_steps,
        "epoch": current_epoch,
        "batch_in_epoch": current_batch_in_epoch,
        "batch_size": batch_size,
        "batches_per_epoch": batches_per_epoch,
        "target_epochs": target_epochs,
        "total_planned_steps": total_planned_steps,
        "progress_percent": progress_percent,
        "status": "completed",
        "created_at": started_at,
        "updated_at": finished_at,
        "resumed_from_checkpoint": resumed_from_checkpoint,
        "last_batch_profile": build_batch_profile(current_batch_entry) if current_batch_entry else {},
        "speaker_training_metrics": speaker_training_metrics,
        "latest_metrics": latest_metrics,
    }

    registry = {
        "dataset_version": bundle["dataset_version"],
        "active_training_dir": str(training_dir_path),
        "latest_checkpoint": str(checkpoints_dir / "checkpoint_state.json"),
        "latest_trainer_state": str(training_dir_path / "trainer_state.json"),
        "updated_at": finished_at,
        "training_objective": train_config.get("training_objective"),
        "status": "completed",
        "batch_size": batch_size,
        "target_epochs": target_epochs,
        "batches_per_epoch": batches_per_epoch,
        "total_planned_steps": total_planned_steps,
        "batch_plan_summary": batch_plan_summary,
        "last_global_step": total_completed_steps,
        "last_epoch": current_epoch,
        "last_batch_in_epoch": current_batch_in_epoch,
        "resumed_from_checkpoint": resumed_from_checkpoint,
        "speaker_training_metrics": speaker_training_metrics,
        "latest_metrics": latest_metrics,
    }

    trainer_state_path.write_text(json.dumps(trainer_state, ensure_ascii=True, indent=2), encoding="utf-8")
    checkpoint_state_path.write_text(json.dumps(checkpoint_state, ensure_ascii=True, indent=2), encoding="utf-8")
    trainer_registry_path.write_text(json.dumps(registry, ensure_ascii=True, indent=2), encoding="utf-8")
    aggregated_engine_metrics_path = training_dir_path / "aggregated_engine_metrics.json"
    profile_memory_path = None
    try:
        memory_update = apply_trainer_metrics_to_profile_memory(
            dataset_version=bundle["dataset_version"],
            training_dir=bundle["training_dir"],
            speaker_metrics=speaker_training_metrics,
        )
        profile_memory_path = memory_update["memory_path"]
    except FileNotFoundError:
        aggregated_engine_metrics_payload = {
            "dataset_version": bundle["dataset_version"],
            "generated_at": finished_at,
            "training_dir": bundle["training_dir"],
            "speaker_training_metrics": speaker_training_metrics,
            "latest_metrics": latest_metrics,
            "notes": [
                "This file is used when the bundle is a final aggregated gender engine bundle.",
                "Per-user voice_profile_memory is not required for this trainer run.",
            ],
        }
        aggregated_engine_metrics_path.write_text(
            json.dumps(aggregated_engine_metrics_payload, ensure_ascii=True, indent=2),
            encoding="utf-8",
        )

    return {
        "dataset_version": bundle["dataset_version"],
        "training_dir": bundle["training_dir"],
        "trainer_state_path": str(trainer_state_path),
        "checkpoint_state_path": str(checkpoint_state_path),
        "trainer_registry_path": str(trainer_registry_path),
        "status": "completed",
        "speaker_count": bundle["speaker_count"],
        "sample_count": sample_count,
        "batch_size": batch_size,
        "target_epochs": target_epochs,
        "batches_per_epoch": batches_per_epoch,
        "total_planned_steps": total_planned_steps,
        "completed_global_steps": total_completed_steps,
        "resumed_from_checkpoint": resumed_from_checkpoint,
        "previous_global_step": previous_global_step,
        "simulated_new_steps": len(simulated_new_steps),
        "profile_memory_path": profile_memory_path,
        "aggregated_engine_metrics_path": (
            str(aggregated_engine_metrics_path) if aggregated_engine_metrics_path.exists() else None
        ),
    }


def inspect_synthesis_trainer_status(dataset_version=None, training_dir=None):
    bundle = resolve_or_prepare_bundle(dataset_version=dataset_version, training_dir=training_dir)
    training_dir_path = Path(bundle["training_dir"])
    trainer_state_path = training_dir_path / "trainer_state.json"
    checkpoint_state_path = Path(bundle["checkpoints_dir"]) / "checkpoint_state.json"
    trainer_registry_path = training_dir_path / "trainer_registry.json"

    trainer_state = json.loads(trainer_state_path.read_text(encoding="utf-8")) if trainer_state_path.exists() else {}
    checkpoint_state = json.loads(checkpoint_state_path.read_text(encoding="utf-8")) if checkpoint_state_path.exists() else {}
    trainer_registry = json.loads(trainer_registry_path.read_text(encoding="utf-8")) if trainer_registry_path.exists() else {}

    return {
        "dataset_version": bundle["dataset_version"],
        "training_dir": bundle["training_dir"],
        "status": trainer_state.get("status") or checkpoint_state.get("status") or "not_initialized",
        "progress_percent": trainer_state.get("progress_percent", checkpoint_state.get("progress_percent", 0.0)),
        "current_epoch": trainer_state.get("current_epoch", checkpoint_state.get("epoch", 0)),
        "current_batch_in_epoch": trainer_state.get("current_batch_in_epoch", checkpoint_state.get("batch_in_epoch", 0)),
        "global_step": trainer_state.get("global_step", checkpoint_state.get("global_step", 0)),
        "target_epochs": trainer_state.get("target_epochs", checkpoint_state.get("target_epochs", 0)),
        "batches_per_epoch": trainer_state.get("batches_per_epoch", checkpoint_state.get("batches_per_epoch", 0)),
        "sample_count": trainer_state.get("sample_count", bundle["sample_count"]),
        "speaker_count": trainer_state.get("speaker_count", bundle["speaker_count"]),
        "resumed_from_checkpoint": trainer_state.get("resumed_from_checkpoint", False),
        "latest_metrics": trainer_state.get("latest_metrics", checkpoint_state.get("latest_metrics", {})),
        "trainer_state_path": str(trainer_state_path),
        "checkpoint_state_path": str(checkpoint_state_path),
        "trainer_registry_path": str(trainer_registry_path),
        "updated_at": trainer_registry.get("updated_at") or checkpoint_state.get("updated_at") or trainer_state.get("completed_at"),
    }


def build_stub_metrics(global_step, total_planned_steps, epoch, target_epochs, batch_entry=None, batch_size=1):
    progress_ratio = min(max(global_step / max(total_planned_steps, 1), 0.0), 1.0)
    epoch_ratio = min(max(epoch / max(target_epochs, 1), 0.0), 1.0)
    batch_fill_ratio = min(max((batch_entry or {}).get("sample_count", batch_size) / max(batch_size, 1), 0.0), 1.0)
    speaker_balance_score = min(max((batch_entry or {}).get("speaker_balance_score", 0.5), 0.0), 1.0)
    avg_text_length = float((batch_entry or {}).get("avg_text_length", 0.0) or 0.0)
    avg_duration_seconds = float((batch_entry or {}).get("avg_duration_seconds", 0.0) or 0.0)
    avg_rms_amplitude = float((batch_entry or {}).get("avg_rms_amplitude", 0.0) or 0.0)
    avg_token_count = float((batch_entry or {}).get("avg_token_count", 0.0) or 0.0)
    avg_phoneme_count = float((batch_entry or {}).get("avg_phoneme_count", 0.0) or 0.0)
    avg_suffix_count = float((batch_entry or {}).get("avg_suffix_count", 0.0) or 0.0)
    text_richness_score = min(max(avg_text_length / 80.0, 0.0), 1.0)
    duration_score = min(max(avg_duration_seconds / 4.0, 0.0), 1.0)
    amplitude_score = min(max(avg_rms_amplitude / 0.12, 0.0), 1.0)
    token_density_score = min(max(avg_token_count / 12.0, 0.0), 1.0)
    phoneme_density_score = min(max(avg_phoneme_count / 36.0, 0.0), 1.0)
    morphology_score = min(max(avg_suffix_count / 4.0, 0.0), 1.0)
    batch_quality = (
        (0.22 * batch_fill_ratio)
        + (0.18 * speaker_balance_score)
        + (0.16 * text_richness_score)
        + (0.14 * duration_score)
        + (0.12 * amplitude_score)
        + (0.10 * token_density_score)
        + (0.08 * phoneme_density_score)
    )

    loss = round(max(0.05, SYNTHESIS_STUB_INITIAL_LOSS * (1.0 - (0.50 * progress_ratio) - (0.24 * batch_quality))), 4)
    speaker_consistency_score = round(
        min(0.99, 0.34 + (0.31 * progress_ratio) + (0.23 * speaker_balance_score) + (0.10 * amplitude_score)),
        4,
    )
    pronunciation_score = round(
        min(
            0.99,
            0.26
            + (0.24 * progress_ratio)
            + (0.18 * text_richness_score)
            + (0.15 * token_density_score)
            + (0.12 * phoneme_density_score)
            + (0.05 * morphology_score),
        ),
        4,
    )
    prosody_alignment_score = round(
        min(
            0.99,
            0.24
            + (0.24 * epoch_ratio)
            + (0.10 * progress_ratio)
            + (0.16 * duration_score)
            + (0.14 * amplitude_score)
            + (0.12 * text_richness_score),
        ),
        4,
    )

    return {
        "loss": loss,
        "speaker_consistency_score": speaker_consistency_score,
        "pronunciation_score": pronunciation_score,
        "prosody_alignment_score": prosody_alignment_score,
        "batch_fill_ratio": round(batch_fill_ratio, 4),
        "speaker_balance_score": round(speaker_balance_score, 4),
        "text_richness_score": round(text_richness_score, 4),
        "duration_score": round(duration_score, 4),
        "amplitude_score": round(amplitude_score, 4),
        "token_density_score": round(token_density_score, 4),
        "phoneme_density_score": round(phoneme_density_score, 4),
        "morphology_score": round(morphology_score, 4),
    }


def resolve_or_prepare_bundle(dataset_version=None, run_summary_path=None, training_dir=None):
    if training_dir:
        training_dir_path = Path(training_dir).resolve()
        train_config_path = training_dir_path / "train_config.json"
        speaker_map_path = training_dir_path / "speaker_map.json"
        training_manifest_path = training_dir_path / "training_manifest.json"
        batch_plan_path = training_dir_path / "batch_plan.json"
        checkpoints_dir = training_dir_path / "checkpoints"

        if not train_config_path.exists():
            raise FileNotFoundError(f"train_config.json was not found: {train_config_path}")

        train_config = json.loads(train_config_path.read_text(encoding="utf-8"))
        speaker_map = json.loads(speaker_map_path.read_text(encoding="utf-8")) if speaker_map_path.exists() else {}

        return {
            "dataset_version": train_config.get("dataset_version") or training_dir_path.name,
            "training_dir": str(training_dir_path),
            "checkpoints_dir": str(checkpoints_dir),
            "training_manifest_path": str(training_manifest_path),
            "speaker_map_path": str(speaker_map_path),
            "train_config_path": str(train_config_path),
            "batch_plan_path": str(batch_plan_path),
            "speaker_count": len(speaker_map),
            "sample_count": train_config.get("sample_count", 0),
        }

    return prepare_synthesis_training_bundle(
        dataset_version=dataset_version,
        run_summary_path=run_summary_path,
    )


def load_batch_plan(batch_plan_path):
    if not batch_plan_path:
        return {"summary": {}, "batches": []}

    path = Path(batch_plan_path)
    if not path.exists():
        return {"summary": {}, "batches": []}

    return json.loads(path.read_text(encoding="utf-8"))


def build_batches_by_epoch(planned_batches, *, target_epochs, fallback_batches_per_epoch):
    if planned_batches:
        batches_by_epoch = {}
        for entry in planned_batches:
            epoch = int(entry.get("epoch", 1) or 1)
            batches_by_epoch.setdefault(epoch, []).append(entry)
        return batches_by_epoch

    return {
        epoch: [
            {
                "epoch": epoch,
                "batch_in_epoch": batch_index,
                "sample_count": 0,
                "submission_ids": [],
                "speaker_ids": [],
                "unique_speaker_count": 0,
                "dominant_gender": "unknown",
                "avg_text_length": 0.0,
                "speaker_balance_score": 0.0,
            }
            for batch_index in range(1, fallback_batches_per_epoch + 1)
        ]
        for epoch in range(1, target_epochs + 1)
    }


def build_epoch_progress(batches_by_epoch, *, target_epochs):
    epoch_progress = []
    simulated_global_step = 0
    for epoch in range(1, target_epochs + 1):
        epoch_batches = batches_by_epoch.get(epoch, [])
        planned_batches = max(1, len(epoch_batches))
        epoch_start_step = simulated_global_step
        simulated_global_step += planned_batches
        epoch_progress.append(
            {
                "epoch": epoch,
                "planned_batches": planned_batches,
                "start_global_step": epoch_start_step,
                "end_global_step": simulated_global_step,
                "status": "planned",
            }
        )
    return epoch_progress


def get_batch_entry_for_step(*, global_step, planned_batches, batches_by_epoch, batch_size, sample_count):
    if global_step <= 0:
        return {
            "epoch": 0,
            "batch_in_epoch": 0,
            "sample_count": 0,
            "submission_ids": [],
            "speaker_ids": [],
            "unique_speaker_count": 0,
            "dominant_gender": "unknown",
            "avg_text_length": 0.0,
            "speaker_balance_score": 0.0,
        }

    if planned_batches and global_step <= len(planned_batches):
        return planned_batches[global_step - 1]

    counted_steps = 0
    for epoch in sorted(batches_by_epoch.keys()):
        epoch_batches = batches_by_epoch[epoch]
        if global_step <= counted_steps + len(epoch_batches):
            return epoch_batches[global_step - counted_steps - 1]
        counted_steps += len(epoch_batches)

    return {
        "epoch": 0,
        "batch_in_epoch": 0,
        "sample_count": min(batch_size, sample_count) if sample_count > 0 else 0,
        "submission_ids": [],
        "speaker_ids": [],
        "unique_speaker_count": 0,
        "dominant_gender": "unknown",
        "avg_text_length": 0.0,
        "speaker_balance_score": 0.0,
    }


def build_batch_profile(batch_entry):
    if not batch_entry:
        return {}

    return {
        "sample_count": batch_entry.get("sample_count", 0),
        "unique_speaker_count": batch_entry.get("unique_speaker_count", 0),
        "dominant_gender": batch_entry.get("dominant_gender"),
        "avg_text_length": batch_entry.get("avg_text_length", 0.0),
        "avg_duration_seconds": batch_entry.get("avg_duration_seconds", 0.0),
        "avg_rms_amplitude": batch_entry.get("avg_rms_amplitude", 0.0),
        "avg_token_count": batch_entry.get("avg_token_count", 0.0),
        "avg_phoneme_count": batch_entry.get("avg_phoneme_count", 0.0),
        "avg_suffix_count": batch_entry.get("avg_suffix_count", 0.0),
        "speaker_ids": batch_entry.get("speaker_ids", []),
        "speaker_balance_score": batch_entry.get("speaker_balance_score", 0.0),
    }


def build_speaker_training_metrics(progress_history):
    speaker_buckets = {}

    for item in progress_history:
        batch_profile = item.get("batch_profile") or {}
        metrics = item.get("metrics") or {}
        for speaker_id in batch_profile.get("speaker_ids", []):
            bucket = speaker_buckets.setdefault(
                speaker_id,
                {
                    "speaker_id": speaker_id,
                    "seen_batches": 0,
                    "speaker_consistency_score": 0.0,
                    "pronunciation_score": 0.0,
                    "prosody_alignment_score": 0.0,
                    "loss": 0.0,
                    "stability_score": 0.0,
                },
            )
            bucket["seen_batches"] += 1
            bucket["speaker_consistency_score"] += float(metrics.get("speaker_consistency_score", 0.0) or 0.0)
            bucket["pronunciation_score"] += float(metrics.get("pronunciation_score", 0.0) or 0.0)
            bucket["prosody_alignment_score"] += float(metrics.get("prosody_alignment_score", 0.0) or 0.0)
            bucket["loss"] += float(metrics.get("loss", 0.0) or 0.0)

    result = {}
    for speaker_id, bucket in speaker_buckets.items():
        seen_batches = max(bucket["seen_batches"], 1)
        avg_consistency = bucket["speaker_consistency_score"] / seen_batches
        avg_pronunciation = bucket["pronunciation_score"] / seen_batches
        avg_prosody = bucket["prosody_alignment_score"] / seen_batches
        avg_loss = bucket["loss"] / seen_batches
        stability_score = max(
            0.0,
            min(
                0.99,
                (0.35 * avg_consistency) + (0.35 * avg_pronunciation) + (0.20 * avg_prosody) + (0.10 * (1.0 - min(avg_loss, 1.0))),
            ),
        )
        result[speaker_id] = {
            "seen_batches": bucket["seen_batches"],
            "avg_speaker_consistency_score": round(avg_consistency, 4),
            "avg_pronunciation_score": round(avg_pronunciation, 4),
            "avg_prosody_alignment_score": round(avg_prosody, 4),
            "avg_loss": round(avg_loss, 4),
            "stability_score": round(stability_score, 4),
        }

    return result
