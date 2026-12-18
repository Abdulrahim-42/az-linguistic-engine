"""Import offline Whisper (Colab/Kaggle) transcripts back into provenance_*.json.

The Colab/Kaggle GPU stage transcribes the ingested clips with an independent
model (e.g. `openai/whisper-large-v3`) and writes a CSV. This tool delivers that
CSV into the dataset so the segments get text and enter the human-verify gate
(sovereignty §8) — the same gate Gemini-produced candidates use.

Expected CSV columns (header row required):
  sample_id : "yt:<video_id>:<segment_stem>"   (preferred, what apply_qc_results uses)
              OR provide separate `video_id` + `segment_stem` columns
  text      : the transcribed text (also accepts `asr_text` or `transcript`)

Example row:
  yt:3YXX11igaOw,seg_0007,"Salam, bu gün hava çox gözəldir."

Safety (rule #4 — never fake/overwrite stored text):
  - a segment that already has text is SKIPPED unless --overwrite is passed
  - the previous status is kept in `prev_transcript_status` when overwriting
  - --dry-run prints the plan without writing anything

Status written (default `unverified_whisper`) must be a human-verify-eligible
status: the bot review queue shows `unverified_gemini` / `unverified_whisper`
(see services/youtube_pipeline_service.pending_transcripts).

Usage (on the server, inside apps/ml-engine):
  python tools/import_transcripts.py --csv ~/whisper_out.csv --dry-run
  python tools/import_transcripts.py --csv ~/whisper_out.csv
  python tools/import_transcripts.py --csv ~/whisper_out.csv --overwrite
"""

import argparse
import csv
import json
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DATASET_ROOT = Path(
    os.environ.get("DATA_STORAGE_PATH", str(REPO_ROOT / "data" / "telegram-collector-dataset"))
)
METADATA_DIR = DATASET_ROOT / "metadata"
RECORDS_FILE = METADATA_DIR / "records.csv"

TEXT_KEYS = ("asr_text", "text", "transcript")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_sample_id(sample_id: str) -> tuple[str | None, str | None]:
    """'yt:<video_id>:<segment_stem>' -> (video_id, stem). Crowd ids -> (None, None)."""
    parts = (sample_id or "").split(":", 2)
    if len(parts) == 3 and parts[0] == "yt":
        return parts[1], parts[2]
    return None, None


def _row_key(row: dict) -> tuple[str | None, str | None]:
    """Resolve (video_id, segment_stem) from a CSV row, flexibly."""
    video_id, stem = _parse_sample_id((row.get("sample_id") or "").strip())
    if video_id and stem:
        return video_id, stem
    video_id = (row.get("video_id") or "").strip() or None
    stem = (row.get("segment_stem") or row.get("stem") or "").strip() or None
    return video_id, stem


def _row_text(row: dict) -> str:
    for key in TEXT_KEYS:
        value = (row.get(key) or "").strip()
        if value:
            return value
    return ""


def _load_transcripts(csv_path: Path) -> tuple[dict[str, dict[str, str]], int, int]:
    """Return {video_id: {stem: text}} plus (rows_parsed, rows_skipped)."""
    by_video: dict[str, dict[str, str]] = {}
    parsed = skipped = 0
    with csv_path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            video_id, stem = _row_key(row)
            text = _row_text(row)
            if not video_id or not stem or not text:
                skipped += 1
                continue
            by_video.setdefault(video_id, {})[stem] = text
            parsed += 1
    return by_video, parsed, skipped


def _fill_records_text(text_by_path: dict[str, str], *, overwrite: bool) -> int:
    """Fill records.csv `text` column (index 3) for the transcribed processed paths."""
    if not RECORDS_FILE.exists() or not text_by_path:
        return 0
    rows = list(csv.reader(RECORDS_FILE.open("r", encoding="utf-8"), delimiter="|"))
    changed = 0
    for row in rows[1:]:
        if len(row) >= 6 and row[5] in text_by_path and (overwrite or not row[3].strip()):
            row[3] = text_by_path[row[5]]
            changed += 1
    if changed:
        with RECORDS_FILE.open("w", encoding="utf-8", newline="") as handle:
            csv.writer(handle, delimiter="|").writerows(rows)
    return changed


def main() -> None:
    parser = argparse.ArgumentParser(description="Import Whisper transcripts into provenance_*.json")
    parser.add_argument("--csv", required=True, help="path to the Whisper output CSV from Colab/Kaggle")
    parser.add_argument(
        "--status",
        default="unverified_whisper",
        help="status to write (default: unverified_whisper — human-verify gate)",
    )
    parser.add_argument("--overwrite", action="store_true", help="also overwrite segments that already have text")
    parser.add_argument("--dry-run", action="store_true", help="print the plan, write nothing")
    args = parser.parse_args()

    csv_path = Path(args.csv).expanduser()
    if not csv_path.exists():
        raise SystemExit(f"CSV not found: {csv_path}")

    by_video, parsed, skipped_rows = _load_transcripts(csv_path)
    now = _now_iso()
    total = Counter()
    per_video: dict[str, dict] = {}
    records_text: dict[str, str] = {}

    for video_id, seg_map in sorted(by_video.items()):
        prov_path = METADATA_DIR / f"provenance_{video_id}.json"
        if not prov_path.exists():
            total["missing_provenance"] += 1
            continue
        provenance = json.loads(prov_path.read_text(encoding="utf-8"))
        counts = Counter()
        changed = False

        for seg in provenance.get("segments", []):
            path = seg.get("path")
            if not path:
                continue
            text = seg_map.get(Path(path).stem)
            if not text:
                continue
            if (seg.get("transcript") or "").strip() and not args.overwrite:
                counts["skipped_has_text"] += 1
                continue

            seg["transcript"] = text
            if seg.get("transcript_status") not in (None, "", args.status):
                seg["prev_transcript_status"] = seg.get("transcript_status")
            seg["transcript_status"] = args.status
            seg["transcripted_at"] = now
            counts["applied"] += 1
            changed = True
            records_text[path] = text

        if changed and not args.dry_run:
            prov_path.write_text(json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8")
        per_video[video_id] = dict(counts)
        total.update(counts)

    records_filled = 0 if args.dry_run else _fill_records_text(records_text, overwrite=args.overwrite)

    mode = "DRY-RUN" if args.dry_run else "APPLIED"
    print(f"=== import_transcripts [{mode}] status={args.status} overwrite={args.overwrite} ===")
    for video_id, counts in per_video.items():
        print(f"  {video_id}: {counts}")
    print(f"csv rows: parsed={parsed} skipped={skipped_rows}")
    print(f"records.csv text rows filled: {records_filled}")
    print(f"TOTAL: {dict(total)}")


if __name__ == "__main__":
    main()
