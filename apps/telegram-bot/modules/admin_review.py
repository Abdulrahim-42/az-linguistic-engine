import asyncio
import logging
import os
import tempfile
from pathlib import Path

from telegram import ReplyKeyboardMarkup, Update
from telegram.ext import ContextTypes

from services import db as db_service
from services import ml_engine as ml_engine_service
from services import tg_storage as tg_storage_service
from modules import admin_panel as admin_panel_module


logger = logging.getLogger(__name__)

REVIEW_APPROVE = "Təsdiq Et"
REVIEW_REJECT = "Rədd Et"
REVIEW_NEXT = "Növbəti Review"
REVIEW_BACK = admin_panel_module.BTN_BACK_PANEL

# --- YouTube transcript review (human verify gate, sovereignty §8) ---
TX_APPROVE = "✓ Mətn Düzgündür"
TX_APPROVE_VIDEO = "✓ Videonu Toplu Təsdiqlə"
TX_REJECT = "✗ Mətn Yanlışdır"
TX_EDIT = "✎ Mətni Düzəlt"
TX_CANCEL_EDIT = "Düzəlişi Ləğv Et"
TX_NEXT = "Növbəti Transkript"
TX_CHANGE_SEX = "Səsi dəyiş"
TX_BACK = admin_panel_module.BTN_BACK_PANEL

# gender question (only when Gemini can't decide a video)
TX_G_MALE = "Kişi"
TX_G_FEMALE = "Qadın"
TX_G_UNKNOWN = "Naməlum"
GENDER_BY_TEXT = {TX_G_MALE: "male", TX_G_FEMALE: "female", TX_G_UNKNOWN: "unknown"}
GENDER_LABEL = {"male": "Kişi", "female": "Qadın", "unknown": "Naməlum"}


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

    # Gemini candidate transcript (sovereignty §8) — you verify it by ear here.
    transcript = (review_item.get("gemini_transcript") or "").strip()
    if transcript:
        caption += (
            f"\nGemini [{review_item.get('transcript_status') or 'unverified'}]:\n"
            f"{transcript[:400]}"
        )

    if audio_path and audio_path.exists():
        with audio_path.open("rb") as audio_file:
            await update.message.reply_audio(
                audio=audio_file,
                caption=caption,
                reply_markup=build_review_menu(),
            )
        return

    # Local file was moved to the Telegram storage channel -> play it from there
    processed_file_id = review_item.get("processed_file_id")
    if processed_file_id:
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
        tmp.close()
        try:
            if await tg_storage_service.download_file(context, processed_file_id, tmp.name):
                with open(tmp.name, "rb") as audio_file:
                    await update.message.reply_audio(
                        audio=audio_file,
                        caption=caption,
                        reply_markup=build_review_menu(),
                    )
                return
        finally:
            try:
                os.remove(tmp.name)
            except OSError:
                pass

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
        # Human verify gate passed: candidate transcript becomes verified (sovereignty §8)
        if result:
            db_service.verify_submission_transcript(submission_id)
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


# --- YouTube transcript review (human verify gate, sovereignty §8) ---


def build_tx_menu():
    return ReplyKeyboardMarkup(
        [
            [TX_APPROVE, TX_REJECT],
            [TX_APPROVE_VIDEO],
            [TX_EDIT, TX_NEXT],
            [TX_CHANGE_SEX, TX_BACK],
        ],
        resize_keyboard=True,
    )


def build_gender_menu():
    return ReplyKeyboardMarkup(
        [
            [TX_G_MALE, TX_G_FEMALE],
            [TX_G_UNKNOWN],
            [TX_BACK],
        ],
        resize_keyboard=True,
    )


def gender_line(item: dict) -> str:
    """Caption line showing the video's speaker-gender label."""
    gender = (item.get("speaker_gender") or "").strip().lower()
    source = item.get("speaker_gender_source")
    if gender in GENDER_LABEL:
        how = "gemini" if source == "gemini_auto" else ("insan" if source == "human" else "?")
        return f"Səs: {GENDER_LABEL[gender]} ({how})"
    return "Səs: ? (təyin olunmayıb — `Səsi dəyiş` ilə seçin)"


async def show_next_tx_review(update: Update, context: ContextTypes.DEFAULT_TYPE, session: dict):
    payload = ml_engine_service.fetch_pending_transcripts()
    if payload is None:
        await update.message.reply_text(
            "ML engine ilə əlaqə yoxdur — transkript siyahısı alınmadı.",
            reply_markup=build_tx_menu(),
        )
        return
    if payload.get("status") != "ok":
        await update.message.reply_text(
            f"Transkript siyahısı alınmadı.\nSəbəb: {payload.get('error') or 'naməlum'}",
            reply_markup=build_tx_menu(),
        )
        return

    skipped = session.get("tx_skipped") or set()
    all_items = payload.get("items") or []
    items = [i for i in all_items if i.get("path") not in skipped]

    if not items:
        session.pop("tx_current", None)
        if not all_items:
            # transcripts done → make sure every video has a gender label (auto → manual)
            await show_gender_phase(update, context, session)
            return
        msg = (
            f"Bu raundda hamısı keçildi ({len(skipped)} ədəd `Növbəti` ilə).\n"
            "Baştan başlamaq üçün `Transkript Yoxla` düyməsinə yenidən toxunun."
        )
        await update.message.reply_text(msg, reply_markup=build_tx_menu())
        return

    item = items[0]
    session["tx_current"] = {
        "video_id": item.get("video_id"),
        "path": item.get("path"),
        "speaker_gender": item.get("speaker_gender"),
        "title": item.get("title"),
    }

    transcript = (item.get("transcript") or "").strip()
    tx_source = "Whisper" if "whisper" in (item.get("transcript_status") or "") else "Gemini"
    caption = (
        "Transkript yoxlaması (human verify — §8)\n"
        f"Qalan: {len(items)}\n"
        f"Video: {(item.get('title') or '-')[:50]}\n"
        f"Segment: {Path(item.get('path') or '').name} ({item.get('duration_s') or '?'}s)\n"
        f"{gender_line(item)}\n\n"
        f"{tx_source} mətni:\n\"{transcript[:400]}\"\n\n"
        f"{TX_APPROVE} — səs mətnə uyğundur (training-ə hazır)\n"
        f"{TX_REJECT} — mətn yanlışdır (silinir, yenidən yazılır)"
    )

    file_id = item.get("storage_file_id")
    if file_id:
        try:
            await context.bot.send_audio(
                chat_id=update.effective_chat.id,
                audio=file_id,
                caption=caption,
                reply_markup=build_tx_menu(),
            )
            return
        except Exception as exc:
            logger.warning("TX review: send_audio by file_id failed (%s), trying local path", exc)

    path = Path(item.get("path") or "")
    if path.exists():
        with path.open("rb") as audio_file:
            await update.message.reply_audio(
                audio=audio_file,
                caption=caption,
                reply_markup=build_tx_menu(),
            )
        return

    await update.message.reply_text(
        f"Audio tapılmadı.\n\n{caption}",
        reply_markup=build_tx_menu(),
    )


async def show_final_summary(update: Update, session: dict):
    """Everything verified + labeled → merged Dataset Summary as the final screen."""
    payload = ml_engine_service.fetch_training_readiness()
    header = "Bütün transkriptlər yoxlanılıb və cinslər təyin olunub ✓\n\n"
    if payload:
        text = ml_engine_service.build_training_readiness_text(payload)
        await update.message.reply_text(header + text, reply_markup=build_tx_menu())
    else:
        await update.message.reply_text(
            header + "Dataset Summary alınmadı — ML engine-i yoxlayın.",
            reply_markup=build_tx_menu(),
        )


async def ask_gender(update: Update, video: dict, reason: str = ""):
    caption = ((reason + "\n\n") if reason else "") + (
        f"Video: {(video.get('title') or '-')[:60]}\n"
        f"Segment: {video.get('segments', '?')}\n\n"
        "Bu videoda danışan kimdir?"
    )
    await update.message.reply_text(caption, reply_markup=build_gender_menu())


async def show_gender_phase(update: Update, context: ContextTypes.DEFAULT_TYPE, session: dict):
    """After all transcripts verified: ensure every video has a gender label.

    Order: Gemini auto-label (once per session entry) → leftovers asked to the
    human (Gemini inconclusive / quota dead). Fully automatic when Gemini can tell.
    """
    unlabeled = ml_engine_service.fetch_unlabeled_videos()
    if unlabeled is None or unlabeled.get("status") != "ok":
        await update.message.reply_text(
            "Transkriptlər yoxlanıldı ✓, amma cins siyahısı alınmadı (ML engine).",
            reply_markup=build_tx_menu(),
        )
        return
    videos = unlabeled.get("videos") or []

    if videos and not session.get("tx_gender_auto_done"):
        session["tx_gender_auto_done"] = True
        await update.message.reply_text(
            f"Transkriptlər yoxlanıldı ✓\n"
            f"Cins avtomatik təyin edilir ({len(videos)} video, ~{30 * len(videos)} saniyə)..."
        )
        result = await asyncio.to_thread(ml_engine_service.auto_label_gender)
        if result and result.get("status") == "ok":
            if result.get("labeled"):
                await update.message.reply_text(
                    f"Avtomatik təyin olundu: {result['labeled']} video ✓"
                )
            # re-fetch: leftovers (inconclusive/quota) go to the human
            unlabeled = ml_engine_service.fetch_unlabeled_videos()
            videos = (unlabeled or {}).get("videos") or []
        else:
            await update.message.reply_text(
                "Avtomatik təyin uğursuz oldu (kvota/şəbəkə) — əl ilə seçə bilərsiniz."
            )

    if not videos:
        await show_final_summary(update, session)
        return

    session["tx_gender_video"] = videos[0].get("video_id")
    await ask_gender(
        update,
        videos[0],
        reason="Cins təyini lazımdır (avtomatik müəyyən edilmədi):",
    )


async def handle_tx_review_action(update: Update, context: ContextTypes.DEFAULT_TYPE, session: dict):
    text = (update.message.text or "").strip()
    current = session.get("tx_current")

    if text == TX_NEXT:
        session.pop("tx_editing", None)
        if current and current.get("path"):
            skipped = session.setdefault("tx_skipped", set())
            skipped.add(current["path"])
        await show_next_tx_review(update, context, session)
        return True

    if text == TX_CANCEL_EDIT:
        session.pop("tx_editing", None)
        await show_next_tx_review(update, context, session)
        return True

    if text == TX_EDIT:
        if not current or not current.get("path"):
            await update.message.reply_text(
                "Aktiv segment yoxdur. `Növbəti Transkript` düyməsinə basın.",
                reply_markup=build_tx_menu(),
            )
            return True
        session["tx_editing"] = True
        await update.message.reply_text(
            "Düzgün Azərbaycan dili mətnini yazın və göndərin.\n"
            "Düzəliş avtomatik `verified_human` kimi yadda saxlanılacaq.",
            reply_markup=ReplyKeyboardMarkup([[TX_CANCEL_EDIT], [TX_BACK]], resize_keyboard=True),
        )
        return True

    if session.get("tx_editing") and text not in (TX_APPROVE, TX_APPROVE_VIDEO, TX_REJECT, TX_CHANGE_SEX, TX_G_MALE, TX_G_FEMALE, TX_G_UNKNOWN):
        if not current or not current.get("path"):
            session.pop("tx_editing", None)
            await show_next_tx_review(update, context, session)
            return True
        result = ml_engine_service.edit_transcript(
            current.get("video_id"), current.get("path"), text
        )
        session.pop("tx_editing", None)
        if result and result.get("status") == "ok":
            session.pop("tx_current", None)
            skipped = session.get("tx_skipped")
            if skipped:
                skipped.discard(current.get("path"))
            await update.message.reply_text(
                "Düzəldilmiş mətn yadda saxlanıldı ✓ (`verified_human`).",
                reply_markup=build_tx_menu(),
                parse_mode="Markdown",
            )
            await show_next_tx_review(update, context, session)
        else:
            err = (result or {}).get("error") or "ML engine ilə əlaqə qurulmadı"
            await update.message.reply_text(f"Xəta: {err}", reply_markup=build_tx_menu())
        return True

    # answer to the gender question (video-level label)
    if text in GENDER_BY_TEXT:
        video_id = session.get("tx_gender_video")
        if not video_id:
            return False
        gender = GENDER_BY_TEXT[text]
        result = ml_engine_service.set_video_gender(video_id, gender)
        if result and result.get("status") == "ok":
            session.pop("tx_gender_video", None)
            await update.message.reply_text(
                f"Yadda saxlanıldı: {text} ✓", reply_markup=build_tx_menu()
            )
            if session.get("tx_current"):
                # changed from within review → refresh the current segment's caption
                await show_next_tx_review(update, context, session)
            else:
                await show_gender_phase(update, context, session)
        else:
            err = (result or {}).get("error") or "ML engine ilə əlaqə yoxdur"
            await update.message.reply_text(f"Xəta: {err}", reply_markup=build_gender_menu())
        return True

    if text == TX_CHANGE_SEX:
        if not current:
            await update.message.reply_text(
                "Aktiv segment yoxdur.", reply_markup=build_tx_menu()
            )
            return True
        gender = (current.get("speaker_gender") or "").strip().lower()
        video_id = current.get("video_id")
        if gender in ("male", "female"):
            new_gender = "female" if gender == "male" else "male"
            result = ml_engine_service.set_video_gender(video_id, new_gender)
            if result and result.get("status") == "ok":
                current["speaker_gender"] = new_gender
                session["tx_current"] = current
                await update.message.reply_text(
                    f"Səs dəyişdirildi: {GENDER_LABEL[new_gender]} ✓",
                    reply_markup=build_tx_menu(),
                )
                await show_next_tx_review(update, context, session)
            else:
                err = (result or {}).get("error") or "ML engine ilə əlaqə yoxdur"
                await update.message.reply_text(f"Xəta: {err}", reply_markup=build_tx_menu())
            return True
        # unlabeled / unknown → ask the question for this video
        session["tx_gender_video"] = video_id
        await ask_gender(
            update,
            {"video_id": video_id, "title": current.get("title"), "segments": "?"},
            reason="Bu videonun cinsini seçin:",
        )
        return True

    if text == TX_APPROVE_VIDEO:
        if not current or not current.get("video_id"):
            await update.message.reply_text(
                "Aktiv video yoxdur. `Növbəti Transkript` düyməsinə basın.",
                reply_markup=build_tx_menu(),
            )
            return True
        video_id = current["video_id"]
        res = ml_engine_service.verify_youtube_video_bulk(video_id)
        if res and res.get("status") == "ok":
            count = res.get("approved_count", 0)
            session.pop("tx_current", None)
            await update.message.reply_text(
                f"Video ({video_id}) üzrə {count} segment toplu təsdiqləndi ✓",
                reply_markup=build_tx_menu(),
            )
            await show_next_tx_review(update, context, session)
        else:
            await update.message.reply_text(
                "Toplu təsdiq alınmadı. ML engine-i yoxlayın.",
                reply_markup=build_tx_menu(),
            )
        return True

    if text in (TX_APPROVE, TX_REJECT):
        if not current or not current.get("path"):
            await update.message.reply_text(
                "Aktiv segment yoxdur. `Növbəti Transkript` düyməsinə basın.",
                reply_markup=build_tx_menu(),
            )
            return True
        action = "approve" if text == TX_APPROVE else "reject"
        result = ml_engine_service.verify_transcript(
            current.get("video_id"), current.get("path"), action
        )
        if result and result.get("status") == "ok":
            session.pop("tx_current", None)
            skipped = session.get("tx_skipped")
            if skipped:
                skipped.discard(current.get("path"))
            if action == "approve":
                msg = "Təsdiqləndi ✓ — mətn `verified_human`, training-ə hazırdır."
            else:
                msg = "Rədd edildi ✗ — yanlış mətn silindi (yenidən transkripsiya olunacaq)."
            await update.message.reply_text(msg, reply_markup=build_tx_menu(), parse_mode="Markdown")
        else:
            err = (result or {}).get("error") or "ML engine ilə əlaqə qurulmadı"
            await update.message.reply_text(f"Xəta: {err}", reply_markup=build_tx_menu())
            return True
        await show_next_tx_review(update, context, session)
        return True

    return False
