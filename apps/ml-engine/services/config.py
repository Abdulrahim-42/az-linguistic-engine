import os
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[3]
ENV_PATH = ROOT_DIR / ".env"


def load_env_file():
    if not ENV_PATH.exists():
        return

    for raw_line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


load_env_file()

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("DB_PORT", "5432")),
    "dbname": os.getenv("DB_NAME", "az_speech_ml"),
    "user": os.getenv("DB_USER", "postgres"),
}

DB_PASSWORD = os.getenv("DB_PASSWORD", "")

TRAINING_MIN_APPROVED_TOTAL = int(os.getenv("TRAINING_MIN_APPROVED_TOTAL", "20"))
TRAINING_MIN_APPROVED_MALE = int(os.getenv("TRAINING_MIN_APPROVED_MALE", "10"))
TRAINING_MIN_APPROVED_FEMALE = int(os.getenv("TRAINING_MIN_APPROVED_FEMALE", "10"))

DEFAULT_TRAINING_MANIFEST_DIR = ROOT_DIR / "artifacts" / "training-manifests"
TRAINING_MANIFEST_DIR = Path(
    os.getenv("TRAINING_MANIFEST_DIR", str(DEFAULT_TRAINING_MANIFEST_DIR))
).resolve()
DEFAULT_TRAINING_PREPARED_DIR = ROOT_DIR / "artifacts" / "training-prepared"
TRAINING_PREPARED_DIR = Path(
    os.getenv("TRAINING_PREPARED_DIR", str(DEFAULT_TRAINING_PREPARED_DIR))
).resolve()
DEFAULT_TRAINING_RUNS_DIR = ROOT_DIR / "artifacts" / "training-runs"
TRAINING_RUNS_DIR = Path(
    os.getenv("TRAINING_RUNS_DIR", str(DEFAULT_TRAINING_RUNS_DIR))
).resolve()
DEFAULT_VOICE_PROFILE_MEMORY_DIR = ROOT_DIR / "artifacts" / "voice-profile-memory"
VOICE_PROFILE_MEMORY_DIR = Path(
    os.getenv("VOICE_PROFILE_MEMORY_DIR", str(DEFAULT_VOICE_PROFILE_MEMORY_DIR))
).resolve()
DEFAULT_AGGREGATED_REFERENCE_MANIFEST_DIR = ROOT_DIR / "artifacts" / "aggregated-reference-manifests"
AGGREGATED_REFERENCE_MANIFEST_DIR = Path(
    os.getenv("AGGREGATED_REFERENCE_MANIFEST_DIR", str(DEFAULT_AGGREGATED_REFERENCE_MANIFEST_DIR))
).resolve()
DEFAULT_SYNTHESIS_TRAINING_DIR = ROOT_DIR / "artifacts" / "synthesis-training"
SYNTHESIS_TRAINING_DIR = Path(
    os.getenv("SYNTHESIS_TRAINING_DIR", str(DEFAULT_SYNTHESIS_TRAINING_DIR))
).resolve()
DEFAULT_FINAL_ENGINES_DIR = ROOT_DIR / "artifacts" / "final-engines"
FINAL_ENGINES_DIR = Path(
    os.getenv("FINAL_ENGINES_DIR", str(DEFAULT_FINAL_ENGINES_DIR))
).resolve()
SYNTHESIS_STUB_EPOCHS = int(os.getenv("SYNTHESIS_STUB_EPOCHS", "3"))
SYNTHESIS_STUB_BATCH_SIZE = int(os.getenv("SYNTHESIS_STUB_BATCH_SIZE", "4"))
SYNTHESIS_STUB_INITIAL_LOSS = float(os.getenv("SYNTHESIS_STUB_INITIAL_LOSS", "1.0"))
AGGREGATED_REFERENCE_LIMIT = int(os.getenv("AGGREGATED_REFERENCE_LIMIT", "5"))
