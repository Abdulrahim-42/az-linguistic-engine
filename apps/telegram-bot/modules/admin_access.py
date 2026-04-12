from datetime import datetime, timezone

from telegram import Update
from telegram.ext import ContextTypes

from modules import admin_panel as admin_panel_module
from services import admin_auth as admin_auth_service
from services import db as db_service
from services.config import ADMIN_RESET_KEY, ADMIN_TELEGRAM_IDS, SUPER_ADMIN_TELEGRAM_IDS


def is_whitelisted(user_id: int):
    return user_id in ADMIN_TELEGRAM_IDS or user_id in SUPER_ADMIN_TELEGRAM_IDS


def is_admin_authenticated(session: dict):
    return admin_auth_service.is_admin_session_active(session)


async def start_admin_login(update: Update, context: ContextTypes.DEFAULT_TYPE, session: dict):
    user = update.effective_user
    if not is_whitelisted(user.id):
        await update.message.reply_text("Bu bölmə yalnız admin üçündür.")
        return

    db_service.ensure_admin_user(user)
    admin_user = db_service.get_effective_admin_user(user.id)
    if not admin_user or not admin_user.get("password_hash"):
        current_admin_user = db_service.get_admin_user(user.id)
        if current_admin_user and current_admin_user.get("role") == "user":
            await update.message.reply_text("Bu hesab artıq admin panelinə daxil ola bilməz.")
            return
        session["mode"] = "admin_setup_pin"
        await update.message.reply_text("Admin PIN hələ qurulmayıb. Zəhmət olmasa yeni PIN daxil edin.")
        return

    locked_until = admin_user.get("locked_until")
    if locked_until and locked_until.replace(tzinfo=timezone.utc) > datetime.now(timezone.utc):
        await update.message.reply_text("Admin girişi müvəqqəti bloklanıb. Bir az sonra yenidən yoxlayın.")
        return

    session["mode"] = "admin_login_pin"
    await update.message.reply_text("Admin PIN daxil edin.")


async def start_admin_reset(update: Update, context: ContextTypes.DEFAULT_TYPE, session: dict):
    user = update.effective_user
    admin_user = db_service.get_effective_admin_user(user.id)
    if not admin_user:
        await update.message.reply_text("Bu əməliyyat yalnız admin üçündür.")
        return

    session["admin_role"] = admin_user.get("role", session.get("admin_role", "admin"))
    session["mode"] = "admin_reset_key"
    await update.message.reply_text(
        "Reset açarı daxil edin. Qeyd: köhnə PIN göstərilmir, yeni PIN qurulur."
    )


async def handle_admin_auth_text(update: Update, context: ContextTypes.DEFAULT_TYPE, session: dict):
    text = (update.message.text or "").strip()
    user = update.effective_user
    mode = session.get("mode")

    if mode == "admin_setup_pin":
        return await handle_admin_setup_pin(update, user, text, session)
    if mode == "admin_login_pin":
        return await handle_admin_login_pin(update, user, text, session)
    if mode == "admin_reset_key":
        return await handle_admin_reset_key(update, text, session)
    if mode == "admin_reset_new_pin":
        return await handle_admin_reset_new_pin(update, user, text, session)
    if mode == "admin_change_pin":
        return await handle_admin_change_pin_first(update, text, session)
    if mode == "admin_change_pin_confirm":
        return await handle_admin_change_pin_confirm(update, user, text, session)
    return False


async def handle_admin_setup_pin(update, user, text, session):
    if len(text) < 4:
        await update.message.reply_text("PIN ən azı 4 simvol olmalıdır.")
        return True

    password_hash, password_salt = admin_auth_service.hash_pin(text)
    db_service.set_admin_pin(user.id, password_hash, password_salt)
    session["admin_authenticated"] = True
    session["admin_expires_at"] = admin_auth_service.admin_session_expires_at()
    admin_user = db_service.get_effective_admin_user(user.id)
    session["admin_role"] = admin_user.get("role", "admin") if admin_user else "admin"
    admin_panel_module.set_admin_state(session, admin_panel_module.STATE_PANEL)
    await update.message.reply_text("Admin PIN quruldu.")
    await admin_panel_module.show_admin_home(update, session)
    return True


async def handle_admin_login_pin(update, user, text, session):
    admin_user = db_service.get_effective_admin_user(user.id)
    if not admin_user or not admin_user.get("password_hash"):
        await update.message.reply_text("Bu hesab admin panelinə daxil ola bilməz.")
        return True

    if admin_auth_service.verify_pin(text, admin_user["password_hash"], admin_user["password_salt"]):
        db_service.reset_admin_login_failures(user.id)
        session["admin_authenticated"] = True
        session["admin_expires_at"] = admin_auth_service.admin_session_expires_at()
        session["admin_role"] = admin_user.get("role", "admin")
        admin_panel_module.set_admin_state(session, admin_panel_module.STATE_PANEL)
        await update.message.reply_text("Admin girişi uğurludur.")
        await admin_panel_module.show_admin_home(update, session)
        return True

    failed_attempts = int(admin_user.get("failed_attempts") or 0) + 1
    locked_until = None
    if failed_attempts >= admin_auth_service.MAX_FAILED_ATTEMPTS:
        locked_until = admin_auth_service.build_lockout_timestamp()
    db_service.update_admin_login_failure(user.id, failed_attempts, locked_until)
    await update.message.reply_text("PIN yanlışdır.")
    return True


async def handle_admin_reset_key(update, text, session):
    admin_user = db_service.get_effective_admin_user(update.effective_user.id)
    if not admin_user:
        session.clear()
        session["mode"] = "main"
        await update.message.reply_text("Bu əməliyyat yalnız aktiv admin üçündür.")
        return True

    if not ADMIN_RESET_KEY or text != ADMIN_RESET_KEY:
        await update.message.reply_text("Reset açarı yanlışdır.")
        return True

    session["mode"] = "admin_reset_new_pin"
    await update.message.reply_text("Yeni admin PIN daxil edin.")
    return True


async def handle_admin_reset_new_pin(update, user, text, session):
    admin_user = db_service.get_effective_admin_user(user.id)
    if not admin_user:
        session.clear()
        session["mode"] = "main"
        await update.message.reply_text("Bu hesab artıq admin panelinə daxil ola bilməz.")
        return True

    if len(text) < 4:
        await update.message.reply_text("PIN ən azı 4 simvol olmalıdır.")
        return True

    password_hash, password_salt = admin_auth_service.hash_pin(text)
    db_service.set_admin_pin(user.id, password_hash, password_salt)
    session["admin_authenticated"] = True
    session["admin_expires_at"] = admin_auth_service.admin_session_expires_at()
    session["admin_role"] = admin_user.get("role", "admin") if admin_user else "admin"
    admin_panel_module.set_admin_state(session, admin_panel_module.STATE_PANEL)
    await update.message.reply_text("Admin PIN yeniləndi.")
    await admin_panel_module.show_admin_home(update, session)
    return True


async def handle_admin_change_pin_first(update, text, session):
    if text == admin_panel_module.BTN_BACK_PANEL:
        admin_panel_module.set_admin_state(session, admin_panel_module.STATE_PANEL)
        await update.message.reply_text("PIN dəyişikliyi ləğv edildi.")
        await admin_panel_module.show_admin_home(update, session)
        return True

    if len(text) < 4:
        await update.message.reply_text("PIN ən azı 4 simvol olmalıdır.")
        return True

    session["pending_new_pin"] = text
    admin_panel_module.push_admin_state(session, admin_panel_module.STATE_CHANGE_PIN_CONFIRM)
    await update.message.reply_text(
        "Yeni PIN-i təsdiq etmək üçün bir daha daxil edin. Ləğv etmək üçün `Back Admin Panel` yazın.",
        parse_mode="Markdown",
    )
    return True


async def handle_admin_change_pin_confirm(update, user, text, session):
    pending_new_pin = session.get("pending_new_pin")
    if text == admin_panel_module.BTN_BACK_PANEL:
        session.pop("pending_new_pin", None)
        admin_panel_module.set_admin_state(session, admin_panel_module.STATE_PANEL)
        await update.message.reply_text("PIN dəyişikliyi ləğv edildi.")
        await admin_panel_module.show_admin_home(update, session)
        return True

    if pending_new_pin != text:
        session.pop("pending_new_pin", None)
        admin_panel_module.set_admin_state(session, admin_panel_module.STATE_PANEL)
        await update.message.reply_text("PIN təsdiqi uyğun gəlmədi. Köhnə PIN qüvvədə qaldı.")
        await admin_panel_module.show_admin_home(update, session)
        return True

    password_hash, password_salt = admin_auth_service.hash_pin(text)
    db_service.set_admin_pin(user.id, password_hash, password_salt)
    session.pop("pending_new_pin", None)
    admin_panel_module.set_admin_state(session, admin_panel_module.STATE_PANEL)
    await update.message.reply_text("Admin PIN dəyişdirildi.")
    await admin_panel_module.show_admin_home(update, session)
    return True
