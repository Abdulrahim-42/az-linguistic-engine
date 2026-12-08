import asyncio

from telegram import ReplyKeyboardMarkup, Update
from telegram.ext import ContextTypes

from services import db as db_service
from services import ml_engine as ml_engine_service


BTN_ML = "Machine Learning / Speech Learning"
BTN_TTS = "Text to Speech"
BTN_REVIEW = "Admin Review Bölməsi"
BTN_USERS = "User İdarəetməsi"
BTN_DATASET_SUMMARY = "Dataset Summary"
BTN_CREATE_TRAINING = "Training Job Yarat"
BTN_TRAINING_STATUS = "Training Status"
BTN_SYNTHESIS_TRAINER_STATUS = "Synthesis Trainer Status"
BTN_YOUTUBE = "YouTube İngest"
BTN_TX_REVIEW = "Transkript Yoxla"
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

STATE_PANEL = "admin_panel"
STATE_USERS = "admin_users"
STATE_REVIEW = "admin_review"
STATE_ADMINS = "admin_admins"
STATE_CHANGE_PIN = "admin_change_pin"
STATE_CHANGE_PIN_CONFIRM = "admin_change_pin_confirm"
STATE_YOUTUBE = "admin_youtube"
STATE_TX_REVIEW = "admin_tx_review"


def build_admin_menu(role: str):
    rows = [[BTN_REVIEW], [BTN_USERS], [BTN_DATASET_SUMMARY], [BTN_CHANGE_PIN, BTN_LOGOUT], [BTN_ML, BTN_TTS]]
    if role == "super_admin":
        rows.insert(3, [BTN_CREATE_TRAINING, BTN_TRAINING_STATUS])
        rows.insert(4, [BTN_SYNTHESIS_TRAINER_STATUS, BTN_YOUTUBE])
        rows.insert(5, [BTN_TX_REVIEW])
        rows.insert(6, [BTN_ADMINS])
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


async def create_training_job(update: Update, session: dict):
    await update.message.reply_text(
        "Training job hazırlanır (Telegram saxlancdan səslər yoxlanılır)..."
    )
    payload = await asyncio.to_thread(
        ml_engine_service.create_training_job,
        requested_by=str(update.effective_user.id),
    )
    if payload:
        session["last_training_dataset_version"] = payload.get("dataset_version")
        session["last_training_dir"] = payload.get("training_dir")
    await update.message.reply_text(
        ml_engine_service.build_training_job_text(payload),
        reply_markup=build_admin_menu(session.get("admin_role", "admin")),
    )


async def show_training_status(update: Update, session: dict):
    payload = ml_engine_service.fetch_training_status()
    await update.message.reply_text(
        ml_engine_service.build_training_status_text(payload),
        reply_markup=build_admin_menu(session.get("admin_role", "admin")),
    )


async def process_youtube_url(update: Update, session: dict, url: str):
    """Ingest a YouTube URL, then Gemini-transcribe the segments (sovereignty §8)."""
    role = session.get("admin_role", "admin")
    await update.message.reply_text(
        "YouTube ingest başladı — yükləmə və bölünmə bir neçə dəqiqə çəkə bilər..."
    )

    # Run in a thread: download+split blocks (and can take minutes)
    payload = await asyncio.to_thread(ml_engine_service.ingest_youtube, url)
    await update.message.reply_text(ml_engine_service.build_youtube_ingest_text(payload))

    if payload and payload.get("status") == "ok" and payload.get("segments_kept", 0) > 0:
        await update.message.reply_text(
            "Gemini transkripsiya başladı... (free tier, bir neçə dəqiqə)"
        )
        transcribe_payload = await asyncio.to_thread(
            ml_engine_service.transcribe_youtube, payload["video_id"]
        )
        await update.message.reply_text(
            ml_engine_service.build_youtube_transcribe_text(transcribe_payload)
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


async def show_synthesis_trainer_status(update: Update, session: dict):
    dataset_version = session.get("last_training_dataset_version")
    training_dir = session.get("last_training_dir")

    if not dataset_version:
        training_jobs_payload = ml_engine_service.fetch_training_status(limit=10)
        jobs = (training_jobs_payload or {}).get("jobs") or []
        preferred_job = next((job for job in jobs if job.get("status") == "completed"), None)
        fallback_job = jobs[0] if jobs else None
        selected_job = preferred_job or fallback_job
        if selected_job:
            dataset_version = selected_job.get("dataset_version")
            session["last_training_dataset_version"] = dataset_version
            session["last_training_dir"] = None

    payload = ml_engine_service.fetch_synthesis_trainer_status(
        dataset_version=dataset_version,
        training_dir=training_dir,
    )
    await update.message.reply_text(
        ml_engine_service.build_synthesis_trainer_status_text(payload),
        reply_markup=build_admin_menu(session.get("admin_role", "admin")),
    )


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

    if role == "super_admin" and text == BTN_CREATE_TRAINING:
        await create_training_job(update, session)
        return True

    if role == "super_admin" and text == BTN_TRAINING_STATUS:
        await show_training_status(update, session)
        return True

    if role == "super_admin" and text == BTN_SYNTHESIS_TRAINER_STATUS:
        await show_synthesis_trainer_status(update, session)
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
