import asyncio
import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path

from telegram import ReplyKeyboardMarkup, Update
from telegram.ext import ContextTypes

from services import db as db_service
from services import ml_engine as ml_engine_service

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[3]
QC_DIR = REPO_ROOT / "artifacts" / "qc-spotchecks"
QC_SAMPLE_SIZE = 20


BTN_ML = "Machine Learning / Speech Learning"
BTN_TTS = "Text to Speech"
BTN_REVIEW = "Admin Review Bölməsi"
BTN_USERS = "User İdarəetməsi"
BTN_DATASET_SUMMARY = "Dataset Summary"
BTN_EXPORT_COLAB = "Colab Dataset Export"
BTN_MONITOR = "System Monitor"
BTN_VIDEOS = "Videolar & Səslər"
BTN_YOUTUBE = "YouTube İngest"
BTN_TX_REVIEW = "Transkript Yoxla"
BTN_QC_SPOTCHECK = "🔍 QC Nümunə Yoxla"
BTN_CHANGE_PIN = "PIN-i Dəyiş"
BTN_LOGOUT = "Çıxış"

BTN_NEXT_USER = "Növbəti User"
BTN_BLOCK_USER = "Useri Blok Et"
BTN_UNBLOCK_USER = "Useri Blokdan Çıxar"
BTN_USER_TO_ADMIN = "Bu Useri Admin Et"
BTN_BACK_PANEL = "Admin Panelə Qayıt"

BTN_ADMINS = "Admin İdarəetməsi"
BTN_NEXT_ADMIN = "Növbəti Admin"
BTN_PROMOTE_ADMIN = "Admin Et"
BTN_PROMOTE_SUPER = "Super Admin Et"
BTN_DEMOTE_USER = "User Et"

BTN_VID_NEXT = "Növbəti Video"
BTN_VID_MALE = "Kişi Et"
BTN_VID_FEMALE = "Qadın Et"
BTN_VID_UNKNOWN = "Naməlum Et"
BTN_VID_TTS = "TTS+STT Et"
BTN_VID_STT = "Yalnız STT Et"
BTN_VID_PLAY = "▶️ Səs Göndər"
BTN_VID_STT_TEST = "STT Yoxla"
BTN_VID_APPROVE = "✓ Videonu Toplu Təsdiqlə"
BTN_VID_REMOVE_FLAGGED = "🗑 Flaglı Səsləri Sil"
BTN_VID_DELETE = "🗑 Video Sil"

STATE_PANEL = "admin_panel"
STATE_USERS = "admin_users"
STATE_REVIEW = "admin_review"
STATE_ADMINS = "admin_admins"
STATE_CHANGE_PIN = "admin_change_pin"
STATE_CHANGE_PIN_CONFIRM = "admin_change_pin_confirm"
STATE_YOUTUBE = "admin_youtube"
STATE_TX_REVIEW = "admin_tx_review"
STATE_VIDEOS = "admin_videos"


def build_admin_menu(role: str):
    rows = [[BTN_REVIEW], [BTN_USERS], [BTN_DATASET_SUMMARY], [BTN_CHANGE_PIN, BTN_LOGOUT], [BTN_ML, BTN_TTS]]
    if role == "super_admin":
        rows.insert(3, [BTN_EXPORT_COLAB, BTN_MONITOR])
        rows.insert(4, [BTN_YOUTUBE, BTN_TX_REVIEW])
        rows.insert(5, [BTN_VIDEOS, BTN_ADMINS])
        rows.insert(6, [BTN_QC_SPOTCHECK])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def build_videos_menu(has_flagged: bool = False):
    rows = [
        [BTN_VID_MALE, BTN_VID_FEMALE, BTN_VID_UNKNOWN],
        [BTN_VID_TTS, BTN_VID_STT],
        [BTN_VID_APPROVE, BTN_VID_NEXT],
        [BTN_VID_PLAY, BTN_VID_STT_TEST],
    ]
    if has_flagged:
        rows.append([BTN_VID_REMOVE_FLAGGED])
    rows.append([BTN_VID_DELETE])
    rows.append([BTN_BACK_PANEL])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def build_user_menu(role: str):
    rows = [
        [BTN_NEXT_USER],
        [BTN_BLOCK_USER, BTN_UNBLOCK_USER],
        [BTN_USER_TO_ADMIN],
        [BTN_DATASET_SUMMARY],
    ]
    if role == "super_admin":
        rows.append([BTN_ADMINS])
    rows.extend(
        [
            [BTN_ML, BTN_TTS],
            [BTN_BACK_PANEL],
        ]
    )
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def build_admin_manage_menu():
    return ReplyKeyboardMarkup(
        [
            [BTN_NEXT_ADMIN],
            [BTN_PROMOTE_ADMIN, BTN_PROMOTE_SUPER],
            [BTN_DEMOTE_USER],
            [BTN_DATASET_SUMMARY],
            [BTN_ML, BTN_TTS],
            [BTN_BACK_PANEL],
        ],
        resize_keyboard=True,
    )


def format_role_label(role: str, is_protected_super_admin: bool):
    role_map = {
        "user": "user",
        "admin": "admin",
        "super_admin": "super admin",
    }
    readable_role = role_map.get(role, role)
    if is_protected_super_admin and role == "super_admin":
        return f"{readable_role} (qorunur)"
    return readable_role


def ensure_admin_stack(session: dict):
    stack = session.get("admin_stack")
    if not isinstance(stack, list) or not stack:
        stack = [STATE_PANEL]
        session["admin_stack"] = stack
    return stack


def current_admin_state(session: dict):
    stack = ensure_admin_stack(session)
    return stack[-1]


def set_admin_state(session: dict, state: str):
    session["mode"] = state
    ensure_admin_stack(session)
    session["admin_stack"] = [STATE_PANEL] if state == STATE_PANEL else [STATE_PANEL, state]


def push_admin_state(session: dict, state: str):
    stack = ensure_admin_stack(session)
    if stack[-1] != state:
        stack.append(state)
    session["mode"] = state


def pop_admin_state(session: dict):
    stack = ensure_admin_stack(session)
    if len(stack) > 1:
        stack.pop()
    session["mode"] = stack[-1]
    return stack[-1]


async def show_admin_home(update: Update, session: dict):
    role = session.get("admin_role", "admin")
    title = "Super Admin panel aktivdir." if role == "super_admin" else "Admin panel aktivdir."
    await update.message.reply_text(
        f"{title} Rolunuz: {role}.",
        reply_markup=build_admin_menu(role),
    )


async def show_dataset_summary(update: Update, session: dict):
    payload = ml_engine_service.fetch_training_readiness()
    summary_text = ml_engine_service.build_training_readiness_text(payload)
    await update.message.reply_text(
        summary_text,
        reply_markup=build_admin_menu(session.get("admin_role", "admin")),
    )


async def send_video_clip(context, chat_id: int, payload: dict) -> bool:
    """Send a clip to the chat — TG file_id first, local file as fallback."""
    caption = f"{payload.get('video_id') or '-'} · {payload.get('duration_s') or '?'}s"
    file_id = payload.get("storage_file_id")
    if file_id:
        try:
            await context.bot.send_document(chat_id=chat_id, document=file_id, caption=caption)
            return True
        except Exception as exc:
            logger.warning("clip send by file_id failed, trying local path: %s", exc)
    path = payload.get("path")
    if path and Path(path).exists():
        try:
            with open(path, "rb") as handle:
                await context.bot.send_document(chat_id=chat_id, document=handle, caption=caption)
            return True
        except Exception as exc:
            logger.warning("clip send by path failed: %s", exc)
    return False


async def show_current_video(update: Update, session: dict):
    payload = await asyncio.to_thread(ml_engine_service.fetch_all_videos)
    videos = (payload or {}).get("videos") or []
    if not videos:
        await update.message.reply_text(
            "Hələ YouTube videosu yoxdur.",
            reply_markup=build_admin_menu(session.get("admin_role", "admin")),
        )
        return
    idx = int(session.get("video_idx") or 0) % len(videos)
    session["video_idx"] = idx
    v = videos[idx]
    session["current_video_id"] = v.get("video_id")
    g_map = {"male": "Kişi", "female": "Qadın", "unknown": "Naməlum"}
    p_map = {"tts_and_stt": "TTS + STT (təmiz tək səs)", "stt_only": "Yalnız STT"}
    mins = round(float(v.get("seconds") or 0.0) / 60.0, 2)
    flagged = int(v.get("flagged") or 0)
    text = (
        f"Video {idx + 1}/{len(videos)}\n\n"
        f"ID: {v.get('video_id')}\n"
        f"Başlıq: {(v.get('title') or '-')[:70]}\n"
        f"Səs cinsi: {g_map.get(v.get('speaker_gender'), v.get('speaker_gender'))} ({v.get('speaker_gender_source', '-')})\n"
        f"Təyinat: {p_map.get(v.get('purpose'), v.get('purpose'))}\n"
        f"Segmentlər: {v.get('verified_human', 0)} təsdiqli / {v.get('transcribed', 0)} TX / {v.get('kept', 0)} cəmi ({mins} dəq)\n"
        f"Flaglı (QC uyğunsuz): {flagged}"
    )
    await update.message.reply_text(text, reply_markup=build_videos_menu(has_flagged=flagged > 0))


async def show_qc_spotcheck(update: Update, context: ContextTypes.DEFAULT_TYPE, session: dict):
    """Send N random verified clips (audio + stored text) for a human QC spot-check."""
    await update.message.reply_text(
        f"🔍 QC nümunə hazırlanır — təsdiqlənmiş səslərdən {QC_SAMPLE_SIZE} təsadüfi nümunə göndərilir..."
    )
    payload = await asyncio.to_thread(ml_engine_service.fetch_qc_sample, QC_SAMPLE_SIZE)
    samples = (payload or {}).get("samples") or []
    if not samples:
        await update.message.reply_text(
            "Nümunə tapılmadı (təsdiqlənmiş səs və ya saxlanca file_id yoxdur).",
            reply_markup=build_admin_menu(session.get("admin_role", "admin")),
        )
        return
    chat_id = update.effective_chat.id
    n = len(samples)
    sent = 0
    for i, s in enumerate(samples, 1):
        caption = f"{i}/{n} · {s.get('video_id')} ({s.get('gender') or '-'})\n{s.get('text', '')[:900]}"
        try:
            await context.bot.send_document(
                chat_id=chat_id, document=s["storage_file_id"], caption=caption
            )
            sent += 1
        except Exception as exc:
            logger.warning("QC sample send failed (%s/%s): %s", i, n, exc)
    session["qc_run"] = {
        "n": n,
        "samples": [
            {"sample_id": s.get("sample_id"), "video_id": s.get("video_id"), "text": s.get("text")}
            for s in samples
        ],
    }
    await update.message.reply_text(
        f"🔍 {sent}/{n} səs göndərildi. Hər səsə qulaq asın və MƏTNİ yoxlayın.\n"
        "SƏHV olanların nömrəsini yazın (məs: `3, 11, 20`). Hamısı düzdürsə `0` yazın.",
        parse_mode="Markdown",
        reply_markup=build_admin_menu(session.get("admin_role", "admin")),
    )


async def finish_qc_spotcheck(update: Update, session: dict, text: str):
    """Grade a QC spot-check: numbers the admin typed are the WRONG samples."""
    run = session.pop("qc_run", None) or {}
    samples = run.get("samples") or []
    n = int(run.get("n") or len(samples))
    nums = {int(x) for x in re.findall(r"\d+", text)}
    wrong = {i for i in nums if 1 <= i <= n}
    correct = max(0, n - len(wrong))
    pct = round(100.0 * correct / n, 1) if n else 0.0
    record = {
        "at": datetime.now(timezone.utc).isoformat(),
        "n": n,
        "wrong_numbers": sorted(wrong),
        "wrong_sample_ids": [samples[i - 1].get("sample_id") for i in sorted(wrong) if 0 < i <= len(samples)],
        "correct": correct,
        "accuracy_pct": pct,
        "samples": samples,
    }
    try:
        QC_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        (QC_DIR / f"qc_spotcheck_{stamp}.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception as exc:
        logger.warning("QC spot-check save failed: %s", exc)
    await update.message.reply_text(
        f"✅ QC nəticəsi: {correct}/{n} uyğun ({pct}%).\n"
        f"Səhv: {', '.join(str(i) for i in sorted(wrong)) or 'yoxdur'}",
        reply_markup=build_admin_menu(session.get("admin_role", "admin")),
    )


async def show_system_monitor(update: Update, session: dict):
    payload = await asyncio.to_thread(ml_engine_service.fetch_system_monitor)
    await update.message.reply_text(
        ml_engine_service.build_system_monitor_text(payload),
        reply_markup=build_admin_menu(session.get("admin_role", "admin")),
    )


async def export_colab_dataset(update: Update, session: dict):
    await update.message.reply_text(
        "Polars ilə Colab üçün Parquet dataset splitləri (train/val/test) hazırlanır..."
    )
    payload = await asyncio.to_thread(ml_engine_service.export_colab_parquet)
    await update.message.reply_text(
        ml_engine_service.build_colab_export_text(payload),
        reply_markup=build_admin_menu(session.get("admin_role", "admin")),
    )


async def _bg_transcribe_and_notify(bot, chat_id: int, video_id: str):
    """Run Gemini transcription in the background without blocking the user's chat."""
    try:
        transcribe_payload = await asyncio.to_thread(
            ml_engine_service.transcribe_youtube, video_id
        )
        await bot.send_message(
            chat_id=chat_id,
            text=ml_engine_service.build_youtube_transcribe_text(transcribe_payload),
        )
    except Exception as exc:
        logger.warning("Background transcribe notify failed for %s: %s", video_id, exc)


async def process_youtube_url(update: Update, session: dict, url: str):
    """Ingest a YouTube URL, then Gemini-transcribe the segments in background."""
    role = session.get("admin_role", "admin")
    await update.message.reply_text(
        "YouTube ingest başladı — yükləmə və bölünmə bir neçə dəqiqə çəkə bilər..."
    )

    # Run in a thread: download+split blocks (and can take minutes)
    payload = await asyncio.to_thread(ml_engine_service.ingest_youtube, url)
    await update.message.reply_text(ml_engine_service.build_youtube_ingest_text(payload))

    if payload and payload.get("status") == "ok" and payload.get("segments_kept", 0) > 0:
        mon = await asyncio.to_thread(ml_engine_service.fetch_system_monitor)
        gem = (mon or {}).get("gemini") or {}
        gstats = gem.get("stats") or {}
        cooldowns = gem.get("cooldowns_seconds") or {}
        cd_txt = ", ".join(f"{m} ({s}s)" for m, s in cooldowns.items()) if cooldowns else "yoxdur"
        await update.message.reply_text(
            "Gemini transkripsiya arxa planda başladı.\n"
            f"• Model: {gstats.get('last_model') or gem.get('primary_model', '-')}\n"
            f"• Gemini limit (429): {gstats.get('rate_limited_429', 0)} | Cooldown: {cd_txt}\n"
            "Botu indi sərbəst işlədə bilərsiniz (`System Monitor` / `Transkript Yoxla`)."
        )
        asyncio.create_task(
            _bg_transcribe_and_notify(
                update.get_bot(), update.effective_chat.id, payload["video_id"]
            )
        )

    await update.message.reply_text(
        "Növbəti linki göndərin və ya qayıdın:", reply_markup=build_admin_menu(role)
    )


async def process_youtube_batch(update: Update, session: dict, urls: list[str]):
    """Ingest multiple URLs or a YouTube playlist/channel into Telegram storage."""
    role = session.get("admin_role", "admin")
    await update.message.reply_text(
        f"YouTube toplu ingest başladı ({len(urls)} mənbə) — yükləmə, bölmə və Telegram saxlanca atma bir neçə dəqiqə çəkə bilər..."
    )
    payload = await asyncio.to_thread(
        ml_engine_service.ingest_youtube_batch,
        urls,
    )
    if not payload:
        await update.message.reply_text(
            "Toplu YouTube ingest alınmadı. ML engine-i yoxlayın.",
            reply_markup=build_admin_menu(role),
        )
        return

    lines = [
        f"Toplu YouTube ingest: {payload.get('status')}",
        f"Tapılan video: {payload.get('sources_expanded', 0)}",
        f"Yeni ingest: {payload.get('ingested', 0)} | Mövcud (keçildi): {payload.get('skipped_existing', 0)} | Xəta: {payload.get('failed', 0)}",
        f"Saxlanan segment: {payload.get('segments_kept', 0)} | Transkripsiya: {payload.get('transcribed', 0)}",
    ]
    for item in (payload.get("results") or [])[:10]:
        title = (item.get("title") or item.get("video_id") or item.get("url") or "-")[:40]
        lines.append(f"• {title} → {item.get('status')} (kept={item.get('segments_kept', 0)}, tx={item.get('transcribed', 0)})")
    await update.message.reply_text("\n".join(lines), reply_markup=build_admin_menu(role))


async def show_next_user(update: Update, session: dict):
    role = session.get("admin_role", "admin")
    current_user_id = session.get("manage_user_id")
    user_row = db_service.get_next_manageable_user(
        current_user_id,
        include_privileged=(role == "super_admin"),
    )
    if not user_row:
        session.pop("manage_user_id", None)
        await update.message.reply_text("Göstəriləcək user yoxdur.", reply_markup=build_user_menu(role))
        return

    session["manage_user_id"] = user_row["id"]
    blocked_text = "BLOCKED" if user_row["is_blocked"] else "ACTIVE"
    current_admin_row = db_service.get_admin_user(user_row["telegram_user_id"])
    current_role = "user"
    is_protected_super_admin = False
    if current_admin_row and current_admin_row.get("is_active"):
        current_role = current_admin_row.get("role", "user")
        is_protected_super_admin = current_admin_row.get("is_protected_super_admin", False)
    role_label = format_role_label(current_role, is_protected_super_admin)
    await update.message.reply_text(
        (
            f"User DB ID: {user_row['id']}\n"
            f"Telegram ID: {user_row['telegram_user_id']}\n"
            f"Speaker: {user_row['speaker_id']}\n"
            f"Name: {user_row.get('first_name') or '-'}\n"
            f"Username: {user_row.get('username') or '-'}\n"
            f"Gender: {user_row.get('gender') or '-'}\n"
            f"Role: {role_label}\n"
            f"Status: {blocked_text}\n"
            f"Blocked Reason: {user_row.get('blocked_reason') or '-'}"
        ),
        reply_markup=build_user_menu(role),
    )


async def block_current_user(update: Update, session: dict):
    role = session.get("admin_role", "admin")
    user_db_id = session.get("manage_user_id")
    if not user_db_id:
        await update.message.reply_text("Əvvəl user seçin.", reply_markup=build_user_menu(role))
        return
    row = db_service.set_user_block_status(user_db_id, True, "Blocked by admin panel")
    await update.message.reply_text(
        f"User #{user_db_id} blok edildi." if row else "Blok zamanı xəta oldu.",
        reply_markup=build_user_menu(role),
    )


async def unblock_current_user(update: Update, session: dict):
    role = session.get("admin_role", "admin")
    user_db_id = session.get("manage_user_id")
    if not user_db_id:
        await update.message.reply_text("Əvvəl user seçin.", reply_markup=build_user_menu(role))
        return
    row = db_service.set_user_block_status(user_db_id, False, None)
    await update.message.reply_text(
        f"User #{user_db_id} blokdan çıxarıldı." if row else "Blokdan çıxarma zamanı xəta oldu.",
        reply_markup=build_user_menu(role),
    )


async def promote_current_user_to_admin(update: Update, session: dict):
    role = session.get("admin_role", "admin")
    user_db_id = session.get("manage_user_id")
    if not user_db_id:
        await update.message.reply_text("Əvvəl user seçin.", reply_markup=build_user_menu(role))
        return

    target_user = db_service.get_user_by_db_id(user_db_id)
    if not target_user:
        await update.message.reply_text("User tapılmadı.", reply_markup=build_user_menu(role))
        return

    row = db_service.set_admin_role(target_user["telegram_user_id"], "admin")
    await update.message.reply_text(
        (
            f"Telegram ID {target_user['telegram_user_id']} üçün adminlik uğurla verildi."
            if row
            else "Adminlik verilərkən xəta oldu."
        ),
        reply_markup=build_user_menu(role),
    )


async def show_next_admin(update: Update, session: dict):
    current_tg_id = session.get("manage_admin_tg_id")
    admin_row = db_service.get_next_admin_user(current_tg_id)
    if not admin_row:
        session.pop("manage_admin_tg_id", None)
        await update.message.reply_text("Göstəriləcək admin/user yoxdur.", reply_markup=build_admin_manage_menu())
        return

    session["manage_admin_tg_id"] = admin_row["telegram_user_id"]
    role_label = format_role_label(
        admin_row.get("role") or "user",
        admin_row.get("is_protected_super_admin", False),
    )
    await update.message.reply_text(
        (
            f"Telegram ID: {admin_row['telegram_user_id']}\n"
            f"Name: {admin_row.get('first_name') or '-'}\n"
            f"Username: {admin_row.get('username') or '-'}\n"
            f"Role: {role_label}\n"
            f"Active: {admin_row.get('is_active')}"
        ),
        reply_markup=build_admin_manage_menu(),
    )


async def set_current_admin_role(update: Update, session: dict, role: str):
    telegram_user_id = session.get("manage_admin_tg_id")
    if not telegram_user_id:
        await update.message.reply_text("Əvvəl admin/user seçin.", reply_markup=build_admin_manage_menu())
        return
    row = db_service.set_admin_role(telegram_user_id, role)
    if not row:
        message = "Rol dəyişdirilərkən xəta oldu."
    elif role == "user" and row.get("role") == "super_admin":
        message = (
            f"Telegram ID {telegram_user_id} qorunan super admindir. "
            "Bu hesab user roluna endirilə bilməz."
        )
    elif row.get("role") == "admin":
        message = f"Telegram ID {telegram_user_id} üçün adminlik uğurla verildi."
    elif row.get("role") == "super_admin":
        message = f"Telegram ID {telegram_user_id} üçün super adminlik uğurla verildi."
    else:
        message = f"Telegram ID {telegram_user_id} user roluna qaytarıldı."
    if telegram_user_id == update.effective_user.id and role == "user":
        if row and row.get("role") == "super_admin":
            await update.message.reply_text(
                message,
                reply_markup=build_admin_manage_menu(),
            )
            return
        session.clear()
        session["mode"] = "main"
        await update.message.reply_text("Siz user roluna qaytarıldınız və admin paneldən çıxarıldınız.")
        return
    await update.message.reply_text(
        message,
        reply_markup=build_admin_manage_menu(),
    )


async def handle_admin_panel_text(update: Update, context: ContextTypes.DEFAULT_TYPE, session: dict):
    text = (update.message.text or "").strip()
    role = session.get("admin_role", "admin")
    mode = current_admin_state(session)

    qc_run = session.get("qc_run")
    if qc_run and mode == STATE_PANEL and text and re.fullmatch(r"[0-9,;\s]+", text):
        await finish_qc_spotcheck(update, session, text)
        return True

    if text == BTN_REVIEW:
        push_admin_state(session, STATE_REVIEW)
        from modules import admin_review as admin_review_module
        await admin_review_module.show_next_review(update, context, session)
        return True

    if text == BTN_USERS:
        push_admin_state(session, STATE_USERS)
        await show_next_user(update, session)
        return True

    if text == BTN_DATASET_SUMMARY:
        await show_dataset_summary(update, session)
        return True

    if role == "super_admin" and text == BTN_EXPORT_COLAB:
        await export_colab_dataset(update, session)
        return True

    if role == "super_admin" and text == BTN_MONITOR:
        await show_system_monitor(update, session)
        return True

    if role == "super_admin" and text == BTN_VIDEOS:
        push_admin_state(session, STATE_VIDEOS)
        session["video_idx"] = 0
        await show_current_video(update, session)
        return True

    if role == "super_admin" and text == BTN_YOUTUBE:
        push_admin_state(session, STATE_YOUTUBE)
        await update.message.reply_text(
            "YouTube bölməsi açıldı.\n\n"
            "Bir video linki, playlist/kanal linki, və ya bir neçə link (alt-alta) göndərin:\n"
            "https://www.youtube.com/watch?v=...\n\n"
            "Video yüklənəcək, nitq QC-dən keçən segmentlərə bölünəcək, Telegram saxlanca atılacaq və Gemini transkripsiya ediləcək.\n\n"
            "Çıxış üçün `Admin Panelə Qayıt` düyməsinə basın."
        )
        return True

    if text == BTN_CHANGE_PIN:
        push_admin_state(session, STATE_CHANGE_PIN)
        await update.message.reply_text("Yeni admin PIN daxil edin. Ləğv etmək üçün `Back Admin Panel` yazın.", parse_mode="Markdown")
        return True

    if role == "super_admin" and text == BTN_TX_REVIEW:
        push_admin_state(session, STATE_TX_REVIEW)
        session.pop("tx_current", None)
        session.pop("tx_skipped", None)  # fresh start on every entry
        session.pop("tx_gender_auto_done", None)
        session.pop("tx_gender_video", None)
        session.pop("tx_editing", None)
        from modules import admin_review as admin_review_module
        await admin_review_module.show_next_tx_review(update, context, session)
        return True

    if role == "super_admin" and text == BTN_QC_SPOTCHECK:
        await show_qc_spotcheck(update, context, session)
        return True

    if text == BTN_LOGOUT:
        session.clear()
        session["mode"] = "main"
        await update.message.reply_text("Admin sessiyası bağlandı.")
        return True

    if text == BTN_BACK_PANEL:
        session.pop("tx_editing", None)
        next_state = pop_admin_state(session)
        if next_state == STATE_PANEL:
            await show_admin_home(update, session)
        elif next_state == STATE_USERS:
            await show_next_user(update, session)
        elif next_state == STATE_REVIEW:
            from modules import admin_review as admin_review_module
            await admin_review_module.show_next_review(update, context, session)
        elif next_state == STATE_ADMINS:
            await show_next_admin(update, session)
        elif next_state == STATE_VIDEOS:
            await show_current_video(update, session)
        return True

    if mode == STATE_VIDEOS:
        vid = session.get("current_video_id")
        pending_delete = session.get("confirm_delete_video")
        if pending_delete:
            session.pop("confirm_delete_video", None)
            if text.strip().lower() in ("bəli", "beli", "yes"):
                res = await asyncio.to_thread(ml_engine_service.delete_youtube_video, pending_delete)
                if (res or {}).get("status") == "ok":
                    msg = (
                        f"🗑 Video ({pending_delete}) silindi.\n"
                        f"Telegram kanalından silinən səs: {res.get('channel_messages_deleted', 0)}\n"
                        f"records.csv-dən silinən sətir: {res.get('records_csv_rows_removed', 0)}"
                    )
                    if res.get("note"):
                        msg += f"\n\n⚠️ {res['note']}"
                else:
                    msg = "Xəta: video silinmədi."
                await update.message.reply_text(msg)
                session["video_idx"] = 0
            else:
                await update.message.reply_text("Silinmə ləğv edildi.")
            await show_current_video(update, session)
            return True
        pending_flag = session.get("confirm_remove_flagged_video")
        if pending_flag:
            session.pop("confirm_remove_flagged_video", None)
            if text.strip().lower() in ("bəli", "beli", "yes"):
                res = await asyncio.to_thread(ml_engine_service.remove_youtube_flagged, pending_flag)
                if (res or {}).get("status") == "ok":
                    msg = (
                        f"🗑 {pending_flag}: {res.get('removed_segments', 0)} flaglı səs silindi.\n"
                        f"Telegram kanalından silinən səs: {res.get('channel_messages_deleted', 0)}\n"
                        f"Qalan sağlam segment: {res.get('kept_segments', 0)}"
                    )
                    if res.get("note"):
                        msg += f"\n\n⚠️ {res['note']}"
                else:
                    msg = "Xəta: flaglı səslər silinmədi."
                await update.message.reply_text(msg)
            else:
                await update.message.reply_text("Silinmə ləğv edildi.")
            await show_current_video(update, session)
            return True
        if text == BTN_VID_NEXT:
            session["video_idx"] = int(session.get("video_idx") or 0) + 1
            await show_current_video(update, session)
            return True
        if not vid:
            await show_current_video(update, session)
            return True
        if text in (BTN_VID_MALE, BTN_VID_FEMALE, BTN_VID_UNKNOWN):
            g_val = {BTN_VID_MALE: "male", BTN_VID_FEMALE: "female", BTN_VID_UNKNOWN: "unknown"}[text]
            res = await asyncio.to_thread(ml_engine_service.set_video_gender, vid, g_val)
            msg = f"Cins yadda saxlanıldı: {text} ✓" if (res or {}).get("status") == "ok" else "Xəta: cins saxlanılmadı."
            await update.message.reply_text(msg)
            await show_current_video(update, session)
            return True
        if text in (BTN_VID_TTS, BTN_VID_STT):
            p_val = "tts_and_stt" if text == BTN_VID_TTS else "stt_only"
            res = await asyncio.to_thread(ml_engine_service.set_video_purpose, vid, p_val)
            msg = f"Təyinat yadda saxlanıldı: {text} ✓" if (res or {}).get("status") == "ok" else "Xəta: təyinat saxlanılmadı."
            await update.message.reply_text(msg)
            await show_current_video(update, session)
            return True
        if text == BTN_VID_PLAY:
            payload = await asyncio.to_thread(ml_engine_service.fetch_random_clip, vid)
            if not payload or payload.get("status") != "ok":
                err = (payload or {}).get("error") or "ML engine ilə əlaqə yoxdur"
                await update.message.reply_text(f"Səs tapılmadı: {err}")
            else:
                ok = await send_video_clip(context, update.effective_chat.id, payload)
                if not ok:
                    await update.message.reply_text("Səs göndərildi (TG və diskdə tapılmadı).")
            await show_current_video(update, session)
            return True
        if text == BTN_VID_STT_TEST:
            await update.message.reply_text(
                "🎙 STT yoxlanılır — lokal Whisper işləyir (5–20 saniyə)..."
            )
            payload = await asyncio.to_thread(ml_engine_service.run_stt_check, vid)
            if not payload:
                await update.message.reply_text("STT xətası: ML engine ilə əlaqə yoxdur.")
            elif payload.get("status") == "failed":
                await update.message.reply_text(f"STT xətası: {payload.get('error') or 'naməlum'}")
            else:
                await send_video_clip(context, update.effective_chat.id, payload)
                if payload.get("status") == "ok":
                    text_out = (payload.get("text") or "").strip() or "(boş nəticə)"
                    await update.message.reply_text(
                        f"🎙 Whisper dedi:\n\n{text_out}\n\n"
                        f"engine: {payload.get('engine')} · səs: {payload.get('duration_s') or '?'}s"
                    )
                else:
                    await update.message.reply_text(
                        f"STT hazır deyil ({payload.get('status')}): "
                        f"{payload.get('error') or 'model tapılmadı'}"
                    )
            await show_current_video(update, session)
            return True
        if text == BTN_VID_APPROVE:
            res = await asyncio.to_thread(ml_engine_service.verify_youtube_video_bulk, vid)
            cnt = (res or {}).get("approved_count", 0)
            await update.message.reply_text(f"Video ({vid}) üzrə {cnt} segment təsdiqləndi ✓")
            await show_current_video(update, session)
            return True
        if text == BTN_VID_REMOVE_FLAGGED:
            session["confirm_remove_flagged_video"] = vid
            await update.message.reply_text(
                f"⚠️ {vid} videosunun QC-flaglı səslərini (Whisper uyğunsuz) silmək istəyirsiniz?\n"
                "Sağlam/təsdiqli segmentlər qalacaq.\n"
                "Təsdiq üçün 'Bəli' yazın, ləğv üçün 'Xeyr'."
            )
            return True
        if text == BTN_VID_DELETE:
            session["confirm_delete_video"] = vid
            await update.message.reply_text(
                f"⚠️ {vid} videosunu və onun Telegram kanalındakı səslərini birdəfəlik silmək istəyirsiniz?\n"
                "Təsdiq üçün 'Bəli' yazın, ləğv üçün 'Xeyr'."
            )
            return True

    if mode == STATE_USERS:
        if text == BTN_NEXT_USER:
            await show_next_user(update, session)
            return True
        if text == BTN_BLOCK_USER:
            await block_current_user(update, session)
            return True
        if text == BTN_UNBLOCK_USER:
            await unblock_current_user(update, session)
            return True
        if text == BTN_USER_TO_ADMIN:
            await promote_current_user_to_admin(update, session)
            return True

    if mode == STATE_YOUTUBE:
        urls = [
            tok.strip()
            for tok in text.replace(",", " ").split()
            if "youtu.be/" in tok.lower() or "youtube.com/" in tok.lower() or tok.lower().startswith("http")
        ]
        if len(urls) > 1 or any(
            k in u.lower() for u in urls for k in ("list=", "/playlist", "/@", "/channel/")
        ):
            await process_youtube_batch(update, session, urls)
            return True
        if len(urls) == 1:
            await process_youtube_url(update, session, urls[0])
            return True
        await update.message.reply_text(
            "Bu YouTube linki deyil. ✅ Nümunə:\n"
            "https://www.youtube.com/watch?v=VIDEO_ID\n\n"
            "Yenidən cəhd edin və ya çıxış üçün `Admin Panelə Qayıt` basın."
        )
        return True

    if role == "super_admin":
        if text == BTN_ADMINS:
            push_admin_state(session, STATE_ADMINS)
            await show_next_admin(update, session)
            return True
        if mode == STATE_ADMINS:
            if text == BTN_NEXT_ADMIN:
                await show_next_admin(update, session)
                return True
            if text == BTN_PROMOTE_ADMIN:
                await set_current_admin_role(update, session, "admin")
                return True
            if text == BTN_PROMOTE_SUPER:
                await set_current_admin_role(update, session, "super_admin")
                return True
            if text == BTN_DEMOTE_USER:
                await set_current_admin_role(update, session, "user")
                return True

    return False
