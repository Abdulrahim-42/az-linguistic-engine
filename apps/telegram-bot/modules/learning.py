import asyncio
import logging
import os

from telegram import ReplyKeyboardMarkup, ReplyKeyboardRemove, Update
from telegram.ext import ContextTypes

from services import db as db_service
from services import i18n
from services import ml_engine as ml_engine_service
from services import storage as storage_service
from services import tg_storage as tg_storage_service


logger = logging.getLogger(__name__)
users_db = storage_service.load_users()
SENTENCES = storage_service.load_sentences()
MIN_VOICE_SECONDS = 1
MAX_VOICE_SECONDS = 20


def build_gender_keyboard(lang):
    return ReplyKeyboardMarkup(
        [[i18n.gender_button(lang, "male"), i18n.gender_button(lang, "female")]],
        one_time_keyboard=True,
        resize_keyboard=True,
    )


async def start_learning(update: Update, context: ContextTypes.DEFAULT_TYPE):
    session = context.chat_data if context else {}
    lang = i18n.get_lang(session)
    user = update.effective_user
    user_id = str(user.id)
    db_user = db_service.get_user_by_telegram_id(user.id)
    if db_user and db_user.get("is_blocked"):
        await update.message.reply_text(
            i18n.t(session, "learning_blocked")
        )
        return

    if user_id in users_db and "gender" in users_db[user_id]:
        await update.message.reply_text(
            i18n.t(
                session,
                "learning_registered",
                first_name=user.first_name,
                gender=i18n.gender_label(lang, users_db[user_id]["gender"]),
            )
        )
        await send_next_sentence(update, context)
        return

    await update.message.reply_text(
        i18n.t(session, "learning_intro", first_name=user.first_name),
        reply_markup=build_gender_keyboard(lang),
    )


async def handle_gender(update: Update, context: ContextTypes.DEFAULT_TYPE):
    session = context.chat_data if context else {}
    lang = i18n.get_lang(session)
    user = update.effective_user
    user_id = str(user.id)
    text = update.message.text or ""
    gender = i18n.gender_from_text(text)

    if not gender:
        await update.message.reply_text(i18n.t(session, "choose_gender"))
        return

    users_db[user_id] = {
        "speaker_id": f"user_{user_id}",
        "gender": gender,
        "current_index": 0,
        "username": user.username or "unknown",
    }
    storage_service.save_users(users_db)
    db_user_id = db_service.upsert_user_in_db(user, gender, users_db[user_id]["speaker_id"])
    if db_user_id is None:
        logger.warning("User %s was saved locally but not persisted to PostgreSQL.", user_id)

    await update.message.reply_text(
        i18n.t(session, "registration_complete", gender=i18n.gender_label(lang, gender)),
        reply_markup=ReplyKeyboardRemove(),
    )
    await send_next_sentence(update, context)


async def send_next_sentence(update: Update, context: ContextTypes.DEFAULT_TYPE):
    session = context.chat_data if context else {}
    user_id = str(update.effective_user.id)
    if user_id not in users_db:
        await start_learning(update, context)
        return

    current_index = users_db[user_id].get("current_index", 0)
    if current_index >= len(SENTENCES):
        await update.message.reply_text(i18n.t(session, "all_sentences_done"))
        return

    sentence = SENTENCES[current_index]
    await update.message.reply_text(
        i18n.t(
            session,
            "read_sentence",
            sentence=sentence,
            min_seconds=MIN_VOICE_SECONDS,
            max_seconds=MAX_VOICE_SECONDS,
        )
    )


async def handle_learning_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    session = context.chat_data if context else {}
    text = update.message.text or ""
    if i18n.gender_from_text(text):
        await handle_gender(update, context)
        return

    await update.message.reply_text(i18n.t(session, "send_voice_prompt"))


async def handle_learning_voice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    session = context.chat_data if context else {}
    user = update.effective_user
    user_id = str(user.id)
    db_user = db_service.get_user_by_telegram_id(user.id)
    if db_user and db_user.get("is_blocked"):
        await update.message.reply_text(
            i18n.t(session, "learning_blocked_voice")
        )
        return

    if user_id not in users_db or "gender" not in users_db[user_id]:
        await start_learning(update, context)
        return

    user_data = users_db[user_id]
    current_index = user_data["current_index"]
    gender = user_data["gender"]
    speaker_id = user_data["speaker_id"]

    if current_index >= len(SENTENCES):
        await update.message.reply_text(i18n.t(session, "all_finished_user"))
        return

    sentence_text = SENTENCES[current_index]
    voice_duration = update.message.voice.duration if update.message.voice else 0

    if voice_duration < MIN_VOICE_SECONDS:
        await update.message.reply_text(i18n.t(session, "voice_too_short"))
        return

    if voice_duration > MAX_VOICE_SECONDS:
        await update.message.reply_text(i18n.t(session, "voice_too_long"))
        return

    try:
        persisted = await storage_service.persist_voice_sample(
            context=context,
            voice=update.message.voice,
            speaker_id=speaker_id,
            gender=gender,
            current_index=current_index,
        )
    except Exception as exc:
        logger.error("Voice persistence failed: %s", exc)
        await update.message.reply_text(i18n.t(session, "voice_processing_error", error=exc))
        return

    record_id = f"{speaker_id}_{current_index:04d}"
    storage_service.append_record(
        record_id=record_id,
        speaker_id=speaker_id,
        gender=gender,
        sentence_text=sentence_text,
        raw_path=persisted["raw_path"],
        processed_path=persisted["processed_path"],
        audio_url=persisted["audio_url"],
    )

    submission_id = db_service.insert_submission(
        user=user,
        speaker_id=speaker_id,
        gender=gender,
        sentence_text=sentence_text,
        raw_path=persisted["raw_path"],
        processed_path=persisted["processed_path"],
        audio_url=persisted["audio_url"],
    )
    if submission_id is None:
        logger.warning("Submission for %s was saved locally but not persisted to PostgreSQL.", speaker_id)
        await update.message.reply_text(i18n.t(session, "db_write_problem"))
        return

    processing_payload = ml_engine_service.trigger_processing_job(submission_id)
    await update.message.reply_text(
        ml_engine_service.build_processing_feedback(processing_payload)
    )

    # Gemini transcription assist (owner-approved exception: sovereignty §8).
    # Best effort — never blocks collection; transcript stays "unverified"
    # until a human checks it in admin review. Runs while the file is still
    # local (before it moves to the Telegram storage channel).
    if (
        processing_payload
        and processing_payload.get("status") == "completed"
        and processing_payload.get("submission_status") != "rejected"
    ):
        try:
            transcript_payload = await asyncio.to_thread(
                ml_engine_service.upload_voice_transcription, persisted["processed_path"]
            )
            if transcript_payload and transcript_payload.get("status") == "ok":
                db_service.set_submission_transcript(
                    submission_id,
                    transcript_payload.get("text"),
                    "unverified_gemini",
                )
            elif transcript_payload and transcript_payload.get("status") == "not_configured":
                logger.info("Gemini not configured — voice transcription skipped")
        except Exception as exc:
            logger.warning("Voice transcription skipped: %s", exc)

    # TEMPORARY (until university server): move audio to the private Telegram
    # channel and keep nothing on local disk. Upload only after processing
    # finished, because QC needs the files locally first.
    if processing_payload and processing_payload.get("status") == "completed":
        raw_file_id = await tg_storage_service.upload_audio(
            context, persisted["raw_path"], caption=f"raw {record_id} #{submission_id}"
        )
        processed_file_id = await tg_storage_service.upload_audio(
            context, persisted["processed_path"], caption=f"processed {record_id} #{submission_id}"
        )
        if raw_file_id and processed_file_id and db_service.set_submission_file_ids(
            submission_id, raw_file_id, processed_file_id
        ):
            for local_path in (persisted["raw_path"], persisted["processed_path"]):
                try:
                    os.remove(local_path)
                except OSError as exc:
                    logger.warning("Could not delete local file %s: %s", local_path, exc)
            logger.info("Submission %s moved to Telegram storage", submission_id)
        else:
            logger.warning(
                "Submission %s kept on local disk (Telegram upload incomplete)", submission_id
            )

    if (
        processing_payload
        and processing_payload.get("status") == "completed"
        and processing_payload.get("submission_status") == "approved"
    ):
        users_db[user_id]["current_index"] += 1
        storage_service.save_users(users_db)
        await send_next_sentence(update, context)
        return

    await update.message.reply_text(
        i18n.t(session, "repeat_sentence")
    )
