import os
from dotenv import load_dotenv


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BOT_DIR = os.path.abspath(os.path.join(BASE_DIR, ".."))
PROJECT_ROOT = os.path.abspath(os.path.join(BOT_DIR, "..", ".."))

load_dotenv(os.path.join(PROJECT_ROOT, ".env"))

BOT_TOKEN = os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_TOKEN")
ML_ENGINE_URL = os.getenv("ML_ENGINE_URL", "http://127.0.0.1:5001")
ADMIN_TELEGRAM_IDS = {
    int(value.strip())
    for value in os.getenv("ADMIN_TELEGRAM_IDS", "").split(",")
    if value.strip().isdigit()
}
SUPER_ADMIN_TELEGRAM_IDS = {
    int(value.strip())
    for value in os.getenv("SUPER_ADMIN_TELEGRAM_IDS", "").split(",")
    if value.strip().isdigit()
}
ADMIN_RESET_KEY = os.getenv("ADMIN_RESET_KEY", "")
ADMIN_SESSION_MINUTES = int(os.getenv("ADMIN_SESSION_MINUTES", "1440"))

DEFAULT_DATASET_DIR = os.path.join(PROJECT_ROOT, "data", "telegram-collector-dataset")
DATASET_DIR = os.path.abspath(os.getenv("DATA_STORAGE_PATH", DEFAULT_DATASET_DIR))
STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "local")

RAW_ROOT = os.path.join(DATASET_DIR, "raw")
PROCESSED_ROOT = os.path.join(DATASET_DIR, "processed")
METADATA_DIR = os.path.join(DATASET_DIR, "metadata")
PROMPTS_DIR = os.path.join(DATASET_DIR, "prompts")
RECORDS_FILE = os.path.join(METADATA_DIR, "records.csv")
SENTENCES_FILE = os.path.join(PROMPTS_DIR, "sentences.txt")
USERS_DB_FILE = os.path.join(METADATA_DIR, "users.json")

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("DB_PORT", "5432")),
    "dbname": os.getenv("DB_NAME", "az_speech_ml"),
    "user": os.getenv("DB_USER", "postgres"),
}
DB_PASSWORD = os.getenv("DB_PASSWORD", "")

# TEMPORARY (until university server): audio stored in this private Telegram channel
TELEGRAM_STORAGE_CHAT_ID = os.getenv("TELEGRAM_STORAGE_CHAT_ID", "")
