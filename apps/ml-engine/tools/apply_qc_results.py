"""Apply Whisper-QC verdicts (qc_results.csv) back onto provenance_*.json.

The Colab notebook (run/colab_train_azlingo.ipynb, "Stage QC" cell) listens to
every hydrated clip with an independent model (openai/whisper-large-v3) and
writes qc_results.csv. This tool relabels each audited YouTube segment:

  verdict == "agree"  -> transcript_status = "verified_machine"  (audio ~= text)
  verdict == "flag"   -> transcript_status = "flagged_qc"        (needs a human)

Safety:
  - the stored transcript text is NEVER modified or deleted (rule #4)
  - the previous status is kept in `prev_transcript_status`
  - segments with no stored text are skipped
  - --dry-run prints the plan without writing anything

Usage (on the server, inside apps/ml-engine):
  python tools/apply_qc_results.py --csv ~/qc_results.csv --dry-run
  python tools/apply_qc_results.py --csv ~/qc_results.csv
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

# only relabel segments that already carry a QC-relevant status
TOUCHABLE_STATUSES = {"verified_human", "verified_machine", "unverified_gemini", "unverified_whisper", "flagged_qc"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_sample_id(sample_id: str) -> tuple[str | None, str | None]:
    """'yt:<video_id>:<segment_stem>' -> (video_id, stem). Crowd ids -> (None, None)."""
    parts = (sample_id or "").split(":", 2)
    if len(parts) == 3 and parts[0] == "yt":
        return parts[1], parts[2]
    return None, None


def _load_verdicts(csv_path: Path, threshold: float) -> tuple[dict[str, dict[str, dict]], int]:
    """Return {video_id: {segment_stem: verdict_row}} and the count of skipped (crowd) rows."""
    by_video: dict[str, dict[str, dict]] = {}
    skipped = 0
    with csv_path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            video_id, stem = _parse_sample_id((row.get("sample_id") or "").strip())
            if not video_id or not stem:
                skipped += 1
                continue
            try:
                wer = float(row.get("wer") or "nan")
            except ValueError:
                wer = float("nan")
            verdict = (row.get("verdict") or "").strip().lower()
            if verdict not in ("agree", "flag"):
                verdict = "agree" if wer <= threshold else "flag"
            by_video.setdefault(video_id, {})[stem] = {
                "wer": wer,
                "cer": row.get("cer") or "",
                "verdict": verdict,
                "asr_text": row.get("asr_text") or "",
            }
    return by_video, skipped


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply qc_results.csv verdicts to provenance_*.json")
    parser.add_argument("--csv", required=True, help="path to qc_results.csv from Colab")
    parser.add_argument("--threshold", type=float, default=0.15, help="WER <= threshold = agree")
    parser.add_argument("--dry-run", action="store_true", help="print the plan, write nothing")
    args = parser.parse_args()

    csv_path = Path(args.csv).expanduser()
    if not csv_path.exists():
        raise SystemExit(f"CSV not found: {csv_path}")

    by_video, skipped_crowd = _load_verdicts(csv_path, args.threshold)
    now = _now_iso()
    total = Counter()
    per_video: dict[str, dict] = {}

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
            verdict_row = seg_map.get(Path(path).stem)
            if not verdict_row:
                continue
            if not (seg.get("transcript") or "").strip():
                counts["skipped_no_text"] += 1
                continue
            status = seg.get("transcript_status")
            if status not in TOUCHABLE_STATUSES:
                counts["skipped_status"] += 1
                continue

            new_status = "verified_machine" if verdict_row["verdict"] == "agree" else "flagged_qc"
            seg["qc_wer"] = round(verdict_row["wer"], 4)
            seg["qc_verdict"] = verdict_row["verdict"]
            seg["qc_asr_text"] = verdict_row["asr_text"]
            seg["qc_checked_at"] = now
            if status != new_status:
                seg["prev_transcript_status"] = status
            seg["transcript_status"] = new_status
            counts[new_status] += 1
            changed = True

        if changed and not args.dry_run:
            prov_path.write_text(json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8")
        per_video[video_id] = dict(counts)
        total.update(counts)

    mode = "DRY-RUN" if args.dry_run else "APPLIED"
    print(f"=== apply_qc_results [{mode}] threshold={args.threshold} ===")
    for video_id, counts in per_video.items():
        print(f"  {video_id}: {counts}")
    print(f"crowd rows skipped (not YouTube): {skipped_crowd}")
    print(f"TOTAL: {dict(total)}")


if __name__ == "__main__":
    main()
