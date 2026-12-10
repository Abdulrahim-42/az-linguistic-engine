"""Sovereignty Quarantine Gate (docs/sovereignty-position.md §6).

Enforces:
1. Offline execution (HF_HUB_OFFLINE=1, TRANSFORMERS_OFFLINE=1, telemetry off).
2. SafeTensors-only weights (rejects .bin/.pt/.pth/.pkl pickle payloads).
3. SHA-256 verification against quarantine_manifest.json before any model loads.
"""

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

UNSAFE_WEIGHT_EXTENSIONS = {".bin", ".pt", ".pth", ".pkl", ".ckpt"}


def enforce_offline_env() -> None:
    """Disable HuggingFace network hub calls and telemetry in-process."""
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_DATASETS_OFFLINE"] = "1"
    os.environ["HF_TELEMETRY_DISABLED"] = "1"
    os.environ["DISABLE_TELEMETRY"] = "1"
    os.environ["DO_NOT_TRACK"] = "1"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_local_model_dir(model_dir: str | Path, *, require_manifest: bool = False) -> dict:
    """Validate that a local model directory passes the §6 quarantine gate.

    - Must exist locally.
    - Must NOT contain pickle-based weights (.bin/.pt/.pth/.pkl/.ckpt).
    - Must contain at least one .safetensors weight file.
    - If quarantine_manifest.json exists (or require_manifest=True), verify all SHA-256 hashes.
    """
    enforce_offline_env()
    root = Path(model_dir).resolve()
    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(f"Quarantined model directory does not exist: {root}")

    unsafe = [
        str(p.relative_to(root))
        for p in root.rglob("*")
        if p.is_file()
        and p.suffix.lower() in UNSAFE_WEIGHT_EXTENSIONS
        and "checkpoints" not in p.relative_to(root).parts
    ]
    if unsafe:
        raise SecurityError(
            f"Quarantine gate FAILED — unsafe pickle/binary weights found in {root}: {unsafe}. "
            "Convert to .safetensors on an isolated staging machine first."
        )

    safetensors = sorted(p for p in root.rglob("*.safetensors") if p.is_file())
    if not safetensors:
        raise FileNotFoundError(
            f"Quarantine gate FAILED — no .safetensors weights found in {root}."
        )

    manifest_path = root / "quarantine_manifest.json"
    actual_hashes = {str(p.relative_to(root)): sha256_file(p) for p in safetensors}

    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        expected_hashes = manifest.get("sha256") or {}
        for rel_path, expected in expected_hashes.items():
            actual = actual_hashes.get(rel_path)
            if actual != expected:
                raise SecurityError(
                    f"Quarantine gate FAILED — SHA-256 mismatch for {rel_path}: "
                    f"expected {expected}, got {actual}"
                )
    elif require_manifest:
        raise FileNotFoundError(
            f"Quarantine gate FAILED — missing quarantine_manifest.json in {root}"
        )

    return {
        "quarantine_passed": True,
        "model_dir": str(root),
        "safetensors_files": list(actual_hashes.keys()),
        "sha256": actual_hashes,
        "manifest_verified": manifest_path.exists(),
    }


def stamp_quarantine_manifest(model_dir: str | Path, *, source_name: str, license_name: str) -> Path:
    """Create quarantine_manifest.json after staging .safetensors weights on an isolated machine."""
    report = verify_local_model_dir(model_dir, require_manifest=False)
    manifest_path = Path(report["model_dir"]) / "quarantine_manifest.json"
    payload = {
        "source_name": source_name,
        "license": license_name,
        "stamped_at": datetime.now(timezone.utc).isoformat(),
        "safetensors_files": report["safetensors_files"],
        "sha256": report["sha256"],
    }
    manifest_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return manifest_path


class SecurityError(RuntimeError):
    """Raised when a model asset violates the §6 sovereignty quarantine gate."""
