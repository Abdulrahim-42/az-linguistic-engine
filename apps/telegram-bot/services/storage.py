import csv
import io
import json
import logging
import os
import shutil
from datetime import datetime

import cloudinary
import cloudinary.uploader
from pydub import AudioSegment

from services.config import (
    BOT_DIR,
    METADATA_DIR,
    PROCESSED_ROOT,
    PROMPTS_DIR,
    RAW_ROOT,
    RECORDS_FILE,
    SENTENCES_FILE,
    STORAGE_BACKEND,
    DATASET_DIR,
    USERS_DB_FILE,
)


logger = logging.getLogger(__name__)

FFMPEG_BIN = shutil.which("ffmpeg") or ""
FFPROBE_BIN = shutil.which("ffprobe") or ""

cloudinary.config(
    cloud_name=os.getenv("CLOUDINARY_CLOUD_NAME"),
    api_key=os.getenv("CLOUDINARY_API_KEY"),
    api_secret=os.getenv("CLOUDINARY_API_SECRET"),
    secure=True,
)

if FFMPEG_BIN and os.path.exists(FFMPEG_BIN):
    AudioSegment.converter = FFMPEG_BIN
    AudioSegment.ffmpeg = FFMPEG_BIN
    if FFPROBE_BIN and os.path.exists(FFPROBE_BIN):
        AudioSegment.ffprobe = FFPROBE_BIN
    local_bin = os.path.dirname(FFMPEG_BIN)
    if local_bin and local_bin not in os.environ["PATH"]:
        os.environ["PATH"] += os.pathsep + local_bin


def ensure_dataset_structure():
    os.makedirs(RAW_ROOT, exist_ok=True)
    os.makedirs(PROCESSED_ROOT, exist_ok=True)
    os.makedirs(METADATA_DIR, exist_ok=True)
    os.makedirs(PROMPTS_DIR, exist_ok=True)
    if not os.path.exists(RECORDS_FILE):
        with open(RECORDS_FILE, "w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file, delimiter="|")
            writer.writerow(
                ["id", "speaker_id", "gender", "text", "raw_path", "processed_path", "audio_url", "date"]
            )
    if not os.path.exists(USERS_DB_FILE):
        with open(USERS_DB_FILE, "w", encoding="utf-8") as file:
            file.write("{}")


def load_sentences():
    try:
        with open(SENTENCES_FILE, "r", encoding="utf-8") as file:
            return [line.strip() for line in file if line.strip()]
    except FileNotFoundError:
        return ["Salam, dunya!", "Bu test cumlesidir."]


def load_users():
    if os.path.exists(USERS_DB_FILE):
        try:
            with open(USERS_DB_FILE, "r", encoding="utf-8") as file:
                return json.load(file)
        except Exception:
            return {}
    return {}


def save_users(users_data):
    with open(USERS_DB_FILE, "w", encoding="utf-8") as file:
        json.dump(users_data, file, ensure_ascii=False, indent=4)


async def persist_voice_sample(context, voice, speaker_id, gender, current_index):
    file_id = voice.file_id
    new_file = await context.bot.get_file(file_id)

    raw_user_folder = os.path.join(RAW_ROOT, speaker_id)
    processed_user_folder = os.path.join(PROCESSED_ROOT, speaker_id)
    os.makedirs(raw_user_folder, exist_ok=True)
    os.makedirs(processed_user_folder, exist_ok=True)

    base_filename = f"{gender}_{speaker_id}_{current_index:04d}"
    raw_ogg_path = os.path.join(raw_user_folder, f"{base_filename}.ogg")
    wav_path = os.path.join(processed_user_folder, f"{base_filename}.wav")

    voice_byte_array = await new_file.download_as_bytearray()
    with open(raw_ogg_path, "wb") as raw_file:
        raw_file.write(voice_byte_array)

    audio = AudioSegment.from_file(io.BytesIO(voice_byte_array), format="ogg")
    audio = audio.set_frame_rate(22050).set_channels(1)
    audio.export(wav_path, format="wav")

    cloud_url = "local_only"
    if os.getenv("CLOUDINARY_CLOUD_NAME"):
        cloud_folder = f"tts_dataset/{gender}/{speaker_id}"
        upload_result = cloudinary.uploader.upload(
            wav_path,
            resource_type="auto",
            public_id=base_filename,
            folder=cloud_folder,
            tags=[gender, speaker_id, "az_tts"],
        )
        cloud_url = upload_result.get("secure_url")
        logger.info("Uploaded to Cloudinary: %s", cloud_url)

    return {
        "base_filename": base_filename,
        "raw_path": raw_ogg_path,
        "processed_path": wav_path,
        "audio_url": cloud_url,
    }


def append_record(record_id, speaker_id, gender, sentence_text, raw_path, processed_path, audio_url):
    date_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(RECORDS_FILE, "a", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, delimiter="|")
        writer.writerow(
            [record_id, speaker_id, gender, sentence_text, raw_path, processed_path, audio_url, date_str]
        )


logger.info("Collector storage backend: %s", STORAGE_BACKEND)
logger.info("Collector dataset root: %s", DATASET_DIR)
ensure_dataset_structure()
