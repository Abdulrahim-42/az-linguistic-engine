import csv
import json
from pathlib import Path


def load_prepared_dataset(prepared_dir: str):
    prepared_path = Path(prepared_dir)
    metadata_csv = prepared_path / "metadata.csv"
    manifest_json = prepared_path / "manifest.json"
    summary_json = prepared_path / "summary.json"

    if not metadata_csv.exists():
        raise FileNotFoundError(f"Prepared metadata.csv was not found: {metadata_csv}")

    rows = []
    with metadata_csv.open("r", encoding="utf-8", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        for row in reader:
            rows.append(row)

    manifest = {}
    if manifest_json.exists():
        manifest = json.loads(manifest_json.read_text(encoding="utf-8"))

    summary = {}
    if summary_json.exists():
        summary = json.loads(summary_json.read_text(encoding="utf-8"))

    return {
        "prepared_dir": str(prepared_path),
        "metadata_csv_path": str(metadata_csv),
        "manifest_path": str(manifest_json) if manifest_json.exists() else None,
        "summary_path": str(summary_json) if summary_json.exists() else None,
        "manifest": manifest,
        "summary": summary,
        "rows": rows,
    }

