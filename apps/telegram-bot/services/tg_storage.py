"""TEMPORARY Telegram storage backend (until the university server arrives).

Audio files are uploaded to a private Telegram channel; the local disk keeps
only the DB record (paths + Telegram file_ids). Use run/fetch-corpus.py to
download everything back before training or dataset-consistency checks.
"""

import logging
import os

from services.config import TELEGRAM_STORAGE_CHAT_ID

logger = logging.getLogger(__name__)


def is_enabled():
    return bool(TELEGRAM_STORAGE_CHAT_ID)


async def upload_audio(context, path, caption=""):
    """Upload a local file to the storage channel. Returns file_id or None."""
    if not TELEGRAM_STORAGE_CHAT_ID:
        return None
    if not path or not os.path.exists(path):
        logger.warning("Telegram storage upload skipped, missing file: %s", path)
        return None
    try:
        with open(path, "rb") as handle:
            message = await context.bot.send_document(
                chat_id=TELEGRAM_STORAGE_CHAT_ID,
                document=handle,
                caption=(caption or os.path.basename(path))[:1024],
            )
        # Telegram converts .ogg/opus uploads into voice notes, so the file can
        # arrive under different media fields — check them all.
        media = (
            message.document
            or message.voice
            or message.audio
            or message.video_note
            or (message.photo[-1] if message.photo else None)
        )
        if media is None:
            logger.error(
                "Telegram storage upload returned no media for %s (msg_id=%s)",
                path,
                message.message_id,
            )
            return None
        file_id = media.file_id
        logger.info("Telegram storage upload OK: %s -> %s", path, file_id)
        return file_id
    except Exception as exc:
        logger.error("Telegram storage upload FAILED for %s: %s", path, exc)
        return None


async def download_file(context, file_id, dest_path):
    """Download a stored file_id back to dest_path. Returns dest_path or None."""
    if not file_id:
        return None
    try:
        telegram_file = await context.bot.get_file(file_id)
        # PTB API name differs across versions
        if hasattr(telegram_file, "download_to_drive"):
            await telegram_file.download_to_drive(dest_path)
        else:
            await telegram_file.download(dest_path)
        logger.info("Telegram storage download OK: %s -> %s", file_id, dest_path)
        return dest_path
    except Exception as exc:
        logger.error("Telegram storage download FAILED for %s: %s", file_id, exc)
        return None
