"""Polars-powered corpus analytics, QC filtering, and Parquet dataset exporter.

Why Polars (and not Pandas):
- Columnar Rust/Arrow engine with low RAM footprint and native Parquet output.
- One dataframe stack across analytics, QC filtering, and ML dataset splits.
"""

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import polars as pl

from services.config import ROOT_DIR
from services.processing_service import get_db_connection
from services.training_service import get_approved_training_samples
from tts.frontend import normalize_az_text

DATASET_ROOT = Path(
    os.environ.get("DATA_STORAGE_PATH", str(ROOT_DIR / "data" / "telegram-collector-dataset"))
)
METADATA_DIR = DATASET_ROOT / "metadata"
TRAINING_DATASETS_DIR = ROOT_DIR / "artifacts" / "training-datasets"


def _load_provenance_segment_index() -> dict[str, dict]:
    """Index per-segment acoustic QC metrics from provenance_*.json by processed path."""
    index: dict[str, dict] = {}
    if not METADATA_DIR.exists():
        return index
    for prov_path in METADATA_DIR.glob("provenance_*.json"):
        try:
            prov = json.loads(prov_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        vid = prov.get("video_id") or prov_path.stem.replace("provenance_", "")
        for seg in prov.get("segments", []):
            path = seg.get("path")
            if not path:
                continue
            index[path] = {
                "video_id": vid,
                "duration_s": float(seg.get("duration_s") or 0.0),
                "rms": seg.get("rms"),
                "peak": seg.get("peak"),
                "voiced_ratio": seg.get("voiced_ratio"),
                "spectral_flatness": seg.get("spectral_flatness"),
                "webrtc_speech_ratio": seg.get("webrtc_speech_ratio"),
                "transcript_status": seg.get("transcript_status") or "none",
                "passed_gate": bool(seg.get("passed_gate", True)),
            }
    return index


def _load_crowd_duration_index() -> dict[int, float]:
    """Read duration_seconds from processing_jobs.payload for crowd submissions."""
    durations: dict[int, float] = {}
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT DISTINCT ON (submission_id)
                        submission_id,
                        (payload->>'duration_seconds')::float AS duration_s
                    FROM processing_jobs
                    WHERE status = 'completed'
                      AND payload ? 'duration_seconds'
                    ORDER BY submission_id, id DESC
                    """
                )
                for row in cur.fetchall() or []:
                    if row.get("submission_id") and row.get("duration_s") is not None:
                        durations[int(row["submission_id"])] = float(row["duration_s"])
    except Exception:
        pass
    return durations


def build_verified_corpus_dataframe() -> pl.DataFrame:
    """Build a typed Polars DataFrame of all training-eligible (approved/verified) samples."""
    samples = get_approved_training_samples()
    prov_index = _load_provenance_segment_index()
    crowd_durations = _load_crowd_duration_index()

    rows = []
    for sample in samples:
        proc_path = sample.get("processed_path") or ""
        qc = prov_index.get(proc_path, {})
        raw_text = (sample.get("prompt_text") or "").strip()
        norm_text = normalize_az_text(raw_text)
        sid = int(sample.get("submission_id") or 0)
        duration_s = float(qc.get("duration_s") or crowd_durations.get(sid) or 0.0)
        rows.append(
            {
                "sample_id": str(sample.get("sample_id") or f"crowd:{sid}"),
                "submission_id": sid,
                "speaker_id": str(sample.get("speaker_id") or "unknown"),
                "gender": str(sample.get("gender") or "unknown").lower(),
                "source_type": str(sample.get("source_type") or "crowd"),
                "purpose": str(sample.get("purpose") or "stt_only"),
                "video_id": str(sample.get("video_id") or ""),
                "text": raw_text,
                "normalized_text": norm_text,
                "text_chars": len(norm_text),
                "word_count": len(norm_text.split()),
                "duration_s": duration_s,
                "rms": float(qc["rms"]) if qc.get("rms") is not None else None,
                "voiced_ratio": float(qc["voiced_ratio"]) if qc.get("voiced_ratio") is not None else None,
                "spectral_flatness": (
                    float(qc["spectral_flatness"]) if qc.get("spectral_flatness") is not None else None
                ),
                "webrtc_speech_ratio": (
                    float(qc["webrtc_speech_ratio"]) if qc.get("webrtc_speech_ratio") is not None else None
                ),
                "audio_path": proc_path,
                "storage_file_id": str(sample.get("storage_file_id") or ""),
                "storage_backend": str(sample.get("storage_backend") or "local"),
            }
        )

    schema = {
        "sample_id": pl.Utf8,
        "submission_id": pl.Int64,
        "speaker_id": pl.Utf8,
        "gender": pl.Utf8,
        "source_type": pl.Utf8,
        "purpose": pl.Utf8,
        "video_id": pl.Utf8,
        "text": pl.Utf8,
        "normalized_text": pl.Utf8,
        "text_chars": pl.Int64,
        "word_count": pl.Int64,
        "duration_s": pl.Float64,
        "rms": pl.Float64,
        "voiced_ratio": pl.Float64,
        "spectral_flatness": pl.Float64,
        "webrtc_speech_ratio": pl.Float64,
        "audio_path": pl.Utf8,
        "storage_file_id": pl.Utf8,
        "storage_backend": pl.Utf8,
    }
    if not rows:
        return pl.DataFrame(schema=schema)

    df = pl.DataFrame(rows, schema=schema)
    return df.with_columns(
        [
            pl.col("text").str.contains(r"\d").alias("had_digits"),
            pl.col("text").str.contains(r"(?i)<noise>|\[noise\]|\[music\]").alias("is_noise_tag"),
            (
                (pl.col("purpose") == "tts_and_stt")
                & (pl.col("word_count") >= 2)
                & (~pl.col("text").str.contains(r"(?i)<noise>|\[noise\]|\[music\]"))
            ).alias("tts_eligible"),
        ]
    )


def summarize_corpus() -> dict:
    """Compute Polars aggregations over the verified training corpus."""
    df = build_verified_corpus_dataframe()
    if df.is_empty():
        return {
            "total_samples": 0,
            "total_seconds": 0.0,
            "total_minutes": 0.0,
            "by_source": [],
            "by_gender": [],
            "by_speaker": [],
            "quality_flags": {"noise_tagged": 0, "had_digits_normalized": 0, "tts_eligible": 0},
        }

    total_seconds = float(df["duration_s"].sum() or 0.0)
    by_source = (
        df.group_by("source_type")
        .agg(
            [
                pl.len().alias("samples"),
                pl.col("duration_s").sum().round(1).alias("seconds"),
                pl.col("word_count").sum().alias("words"),
                pl.col("speaker_id").n_unique().alias("speakers"),
            ]
        )
        .sort("samples", descending=True)
        .to_dicts()
    )
    by_gender = (
        df.group_by("gender")
        .agg(
            [
                pl.len().alias("samples"),
                pl.col("duration_s").sum().round(1).alias("seconds"),
                pl.col("word_count").mean().round(2).alias("avg_words"),
            ]
        )
        .sort("samples", descending=True)
        .to_dicts()
    )
    by_speaker = (
        df.group_by(["speaker_id", "gender", "source_type", "purpose"])
        .agg(
            [
                pl.len().alias("samples"),
                pl.col("duration_s").sum().round(1).alias("seconds"),
                pl.col("word_count").mean().round(2).alias("avg_words"),
            ]
        )
        .sort("samples", descending=True)
        .to_dicts()
    )

    return {
        "total_samples": df.height,
        "total_seconds": round(total_seconds, 1),
        "total_minutes": round(total_seconds / 60.0, 2),
        "unique_speakers": int(df["speaker_id"].n_unique()),
        "by_source": by_source,
        "by_gender": by_gender,
        "by_speaker": by_speaker,
        "quality_flags": {
            "noise_tagged": int(df.filter(pl.col("is_noise_tag")).height),
            "had_digits_normalized": int(df.filter(pl.col("had_digits")).height),
            "tts_eligible": int(df.filter(pl.col("tts_eligible")).height),
        },
    }


def _deterministic_split(sample_id: str, val_ratio: float = 0.1, test_ratio: float = 0.1) -> str:
    """Assign train/val/test deterministically from sample_id hash (reproducible splits)."""
    bucket = int(hashlib.sha256(sample_id.encode("utf-8")).hexdigest()[:8], 16) % 1000
    val_cutoff = int(val_ratio * 1000)
    test_cutoff = val_cutoff + int(test_ratio * 1000)
    if bucket < val_cutoff:
        return "val"
    if bucket < test_cutoff:
        return "test"
    return "train"


def export_parquet_splits(
    dataset_version: str | None = None,
    *,
    purpose_filter: str | None = None,
    val_ratio: float = 0.1,
    test_ratio: float = 0.1,
) -> dict:
    """Filter out noise tags, assign deterministic splits, and export Parquet + JSON stats."""
    df = build_verified_corpus_dataframe()
    clean_df = df.filter((~pl.col("is_noise_tag")) & (pl.col("word_count") >= 1))
    if purpose_filter:
        clean_df = clean_df.filter(pl.col("purpose") == purpose_filter)

    version = dataset_version or f"az_corpus_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
    out_dir = TRAINING_DATASETS_DIR / version
    out_dir.mkdir(parents=True, exist_ok=True)

    if clean_df.is_empty():
        empty_stats = {"dataset_version": version, "total_samples": 0, "splits": {}}
        (out_dir / "dataset_stats.json").write_text(json.dumps(empty_stats, indent=2), encoding="utf-8")
        return {"dataset_version": version, "output_dir": str(out_dir), "total_samples": 0, "splits": {}}

    split_col = [
        _deterministic_split(sid, val_ratio=val_ratio, test_ratio=test_ratio)
        for sid in clean_df["sample_id"].to_list()
    ]
    clean_df = clean_df.with_columns(pl.Series("split", split_col))

    split_paths: dict[str, dict] = {}
    for split_name in ("train", "val", "test"):
        sub = clean_df.filter(pl.col("split") == split_name)
        parquet_path = out_dir / f"{split_name}.parquet"
        sub.write_parquet(parquet_path)
        split_paths[split_name] = {
            "path": str(parquet_path),
            "samples": sub.height,
            "seconds": round(float(sub["duration_s"].sum() or 0.0), 1),
        }

    stats = {
        "dataset_version": version,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "purpose_filter": purpose_filter,
        "total_samples": clean_df.height,
        "total_seconds": round(float(clean_df["duration_s"].sum() or 0.0), 1),
        "splits": split_paths,
    }
    stats_path = out_dir / "dataset_stats.json"
    stats_path.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")

    # Keep only the 3 most recent az_corpus_* exports so repeated clicks don't pile up on disk
    try:
        exports = sorted(
            (p for p in TRAINING_DATASETS_DIR.glob("az_corpus_*") if p.is_dir()),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for old_dir in exports[3:]:
            import shutil
            shutil.rmtree(old_dir, ignore_errors=True)
    except Exception:
        pass

    return {**stats, "output_dir": str(out_dir), "stats_path": str(stats_path)}
