import logging
from pathlib import Path

from telegram import ReplyKeyboardMarkup, Update
from telegram.ext import ContextTypes

from services import db as db_service
from modules import admin_panel as admin_panel_module


logger = logging.getLogger(__name__)

REVIEW_APPROVE = "Təsdiq Et"
REVIEW_REJECT = "Rədd Et"
REVIEW_NEXT = "Növbəti Review"
REVIEW_BACK = admin_panel_module.BTN_BACK_PANEL


def build_review_menu():
    return ReplyKeyboardMarkup(
        [
            [REVIEW_APPROVE, REVIEW_REJECT],
            [REVIEW_NEXT],
            [admin_panel_module.BTN_ML, admin_panel_module.BTN_TTS],
            [REVIEW_BACK],
        ],
        resize_keyboard=True,
    )


async def show_next_review(update: Update, context: ContextTypes.DEFAULT_TYPE, session: dict):
    review_item = db_service.get_next_review_submission()
    if not review_item:
        session.pop("review_submission_id", None)
        await update.message.reply_text(
            "Hazırda `needs_review` siyahısında səs yoxdur.",
            reply_markup=build_review_menu(),
            parse_mode="Markdown",
        )
        return

    session["review_submission_id"] = review_item["id"]
    processed_path = review_item["processed_path"]
    audio_path = Path(processed_path) if processed_path else None

    caption = (
        f"Review item #{review_item['id']}\n"
        f"Speaker: {review_item['speaker_id']} ({review_item['gender']})\n"
        f"Status: {review_item['status']}\n"
        f"Prompt: {review_item['prompt_text']}\n"
        f"Path: {processed_path}\n"
        f"Reason: {extract_review_reason(review_item)}"
    )

    if audio_path and audio_path.exists():
        with audio_path.open("rb") as audio_file:
            await update.message.reply_audio(
                audio=audio_file,
                caption=caption,
                reply_markup=build_review_menu(),
            )
        return

    await update.message.reply_text(
        f"Audio file tapılmadı.\n\n{caption}",
        reply_markup=build_review_menu(),
    )


async def handle_review_action(update: Update, context: ContextTypes.DEFAULT_TYPE, session: dict):
    text = (update.message.text or "").strip()
    submission_id = session.get("review_submission_id")

    if text == REVIEW_NEXT:
        await show_next_review(update, context, session)
        return True

    if text == REVIEW_BACK:
        next_state = admin_panel_module.pop_admin_state(session)
        if next_state == admin_panel_module.STATE_PANEL:
            await admin_panel_module.show_admin_home(update, session)
        else:
            await show_next_review(update, context, session)
        return True

    if submission_id is None:
        await update.message.reply_text(
            "Aktiv review elementi yoxdur. `Növbəti Review` seçin.",
            reply_markup=build_review_menu(),
            parse_mode="Markdown",
        )
        return True

    if text == REVIEW_APPROVE:
        result = db_service.set_submission_review_status(submission_id, "approved")
        await update.message.reply_text(
            f"Submission #{submission_id} `approved` edildi." if result else "Approve zamanı xəta oldu.",
            reply_markup=build_review_menu(),
            parse_mode="Markdown",
        )
        await show_next_review(update, context, session)
        return True

    if text == REVIEW_REJECT:
        result = db_service.set_submission_review_status(submission_id, "rejected")
        await update.message.reply_text(
            f"Submission #{submission_id} `rejected` edildi." if result else "Reject zamanı xəta oldu.",
            reply_markup=build_review_menu(),
            parse_mode="Markdown",
        )
        await show_next_review(update, context, session)
        return True

    return False


def extract_review_reason(review_item):
    payload = review_item.get("payload") or {}
    return payload.get("review_reason") or review_item.get("error_message") or "Manual review required"
