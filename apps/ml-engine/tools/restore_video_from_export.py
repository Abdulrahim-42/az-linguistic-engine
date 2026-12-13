#!/usr/bin/env python3
"""Restore a deleted YouTube video's provenance from a Parquet training export.

Why this exists
---------------
Deleting a video (bot "Video Sil") removes its provenance_{id}.json. For videos
ingested BEFORE Telegram message-id tracking, the channel audio is NOT actually
deleted and the training export Parquet still holds every row (text +
storage_file_id). This tool rebuilds the provenance from that export, so the
video reappears with its audio untouched — no re-download, no re-upload.

When a qc_results.csv is supplied, only segments whose QC verdict == "agree"
become verified_machine; flagged ones are left out. Without a CSV every row
becomes verified_machine.

Usage
-----
  python tools/restore_video_from_export.py --video-id vANQi5Qi99Y \
      --csv ~/qc_results.csv --dry-run
  python tools/restore_video_from_export.py --video-id vANQi5Qi99Y \
      --csv ~/qc_results.csv --title "..."
"""

import argparse
import csv
import json
import os
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DATASET_ROOT = Path(
    os.environ.get("DATA_STORAGE_PATH", str(REPO_ROOT / "data" / "telegram-collector-dataset"))
)
METADATA_DIR = DATASET_ROOT / "metadata"
EXPORTS_ROOT = REPO_ROOT / "artifacts" / "training-datasets"
SPLITS = ("train", "val", "test")
LICENSE_NOTE = (
    "public web source; provenance recorded per report §7. "
    "TTS voice usage requires consent per §10."
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _latest_export() -> Path:
    if not EXPORTS_ROOT.exists():
        raise SystemExit(f"no exports found at {EXPORTS_ROOT}")
    versions = sorted(p for p in EXPORTS_ROOT.iterdir() if p.is_dir())
    if not versions:
        raise SystemExit(f"no export versions under {EXPORTS_ROOT}")
    return versions[-1]


def _load_rows(export_dir: Path, video_id: str) -> list[dict]:
    import polars as pl

    rows: list[dict] = []
    for split in SPLITS:
        f = export_dir / f"{split}.parquet"
        if not f.exists():
            continue
        df = pl.read_parquet(f).filter(pl.col("video_id") == video_id)
        rows.extend(df.to_dicts())
    return rows


def _load_verdicts(csv_path: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            sid = (r.get("sample_id") or "").strip()
            if sid:
                out[sid] = r
    return out


def _stem_from_sample_id(sample_id: str, video_id: str) -> str | None:
    parts = (sample_id or "").split(":")
    if len(parts) == 3 and parts[0] == "yt" and parts[1] == video_id:
        return parts[2]
    return None


def build_provenance(
    video_id: str,
    rows: list[dict],
    verdicts: dict[str, dict],
    *,
    title: str | None,
    channel: str | None,
    export_dir: Path,
) -> tuple[dict, dict]:
    segments: list[dict] = []
    stats = {"kept": 0, "skipped_flag": 0, "skipped_no_verdict": 0, "skipped_bad_id": 0, "with_file_id": 0}
    total_seconds = 0.0

    for r in rows:
        dur = float(r.get("duration_s") or 0.0)
        total_seconds += dur
        sid = r.get("sample_id") or ""
        stem = _stem_from_sample_id(sid, video_id)
        if not stem:
            stats["skipped_bad_id"] += 1
            continue

        verdict_row = verdicts.get(sid)
        if verdicts:
            if verdict_row is None:
                stats["skipped_no_verdict"] += 1
                continue
            if (verdict_row.get("verdict") or "").strip().lower() != "agree":
                stats["skipped_flag"] += 1
                continue

        file_id = r.get("storage_file_id")
        now = _now_iso()
        seg = {
            "path": str(DATASET_ROOT / "processed" / "youtube" / video_id / f"{stem}.wav"),
            "duration_s": round(dur, 2),
            "passed_gate": True,
            "rms": r.get("rms"),
            "voiced_ratio": r.get("voiced_ratio"),
            "spectral_flatness": r.get("spectral_flatness"),
            "webrtc_speech_ratio": r.get("webrtc_speech_ratio"),
            "storage_file_id": file_id,
            "storage_status": "uploaded" if file_id else "local",
            "transcript": (r.get("text") or "").strip(),
            "transcript_status": "verified_machine",
            "transcripted_at": now,
            "verified_at": now,
        }
        if file_id:
            stats["with_file_id"] += 1
        if verdict_row:
            try:
                seg["qc_wer"] = round(float(verdict_row.get("wer") or 0.0), 4)
            except (TypeError, ValueError):
                pass
            seg["qc_verdict"] = "agree"
            seg["qc_asr_text"] = (verdict_row.get("asr_text") or "").strip()
            seg["qc_checked_at"] = now
        segments.append(seg)
        stats["kept"] += 1

    first = rows[0] if rows else {}
    provenance = {
        "ingested_at": _now_iso(),
        "source_url": f"https://www.youtube.com/watch?v={video_id}",
        "source_label": f"youtube:https://www.youtube.com/watch?v={video_id}",
        "video_id": video_id,
        "title": title or video_id,
        "channel": channel or None,
        "source_duration_seconds": round(total_seconds, 1),
        "raw_path": None,
        "raw_sha256": None,
        "segments_kept": len(segments),
        "segments_total": len(rows),
        "segments": segments,
        "license_note": LICENSE_NOTE,
        "purpose": first.get("purpose") or "stt_only",
        "pipeline_stage": "restored_from_export",
        "speaker_gender": first.get("gender") or "unknown",
        "speaker_gender_source": "human",
        "speaker_gender_at": _now_iso(),
        "restored_at": _now_iso(),
        "restored_from_export": export_dir.name,
    }
    return provenance, stats


def main() -> int:
    ap = argparse.ArgumentParser(description="Restore a deleted video's provenance from a training export")
    ap.add_argument("--video-id", required=True)
    ap.add_argument("--csv", help="qc_results.csv (agree/flag per sample_id)")
    ap.add_argument("--export-version", help="export folder name (default: latest)")
    ap.add_argument("--title", default=None)
    ap.add_argument("--channel", default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    video_id = args.video_id.strip()
    export_dir = (EXPORTS_ROOT / args.export_version) if args.export_version else _latest_export()
    if not export_dir.exists():
        raise SystemExit(f"export not found: {export_dir}")

    prov_path = METADATA_DIR / f"provenance_{video_id}.json"
    if prov_path.exists() and not args.force:
        raise SystemExit(f"refusing to overwrite existing {prov_path} (use --force)")

    rows = _load_rows(export_dir, video_id)
    if not rows:
        raise SystemExit(f"no rows for video_id={video_id} in {export_dir}")

    verdicts = _load_verdicts(Path(args.csv).expanduser()) if args.csv else {}
    prov, stats = build_provenance(
        video_id, rows, verdicts, title=args.title, channel=args.channel, export_dir=export_dir
    )

    print(f"export          : {export_dir.name}")
    print(f"rows found      : {len(rows)}")
    print(f"kept (agree)    : {stats['kept']}")
    print(f"dropped flagged : {stats['skipped_flag']}")
    print(f"no verdict      : {stats['skipped_no_verdict']}")
    print(f"bad sample_id   : {stats['skipped_bad_id']}")
    print(f"reused audio    : {stats['with_file_id']} Telegram file_id(s) (no re-upload)")
    print(f"target file     : {prov_path}")

    if args.dry_run:
        print("\n[DRY-RUN] nothing written. First kept segment:")
        print(json.dumps(prov["segments"][0], ensure_ascii=False, indent=2))
        return 0

    METADATA_DIR.mkdir(parents=True, exist_ok=True)
    prov_path.write_text(json.dumps(prov, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nWROTE {prov_path}  ({stats['kept']} segments)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
