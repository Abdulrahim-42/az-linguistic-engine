import logging
from telegram import BotCommand, ReplyKeyboardMarkup, Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters
from modules import admin_access as admin_access_module
from modules import admin_panel as admin_panel_module
from modules import admin_review as admin_review_module
from modules import learning as learning_module
from modules import tts as tts_module
from services.config import BOT_TOKEN
from services import i18n

user_sessions = {}

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

def build_main_menu(session=None):
    return ReplyKeyboardMarkup(
        [
        [i18n.t(session, "mode_learning")],
        [i18n.t(session, "mode_tts")],
        ],
        resize_keyboard=True,
    )


def build_sub_menu(session=None):
    return ReplyKeyboardMarkup(
        [[i18n.t(session, "mode_back")]],
        resize_keyboard=True,
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user_sessions[chat_id] = {"mode": "language_selection"}
    context.chat_data.clear()
    logger.info("/start received from chat_id=%s user_id=%s", chat_id, update.effective_user.id)

    await update.message.reply_text(
        i18n.t(user_sessions[chat_id], "language_prompt"),
        reply_markup=i18n.build_language_menu(),
    )


async def menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start(update, context)


async def ping(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    session = user_sessions.get(chat_id, {"mode": "main"})
    await update.message.reply_text(i18n.t(session, "ping_online"), reply_markup=build_main_menu(session))


async def show_main_menu(update: Update):
    chat_id = update.effective_chat.id
    session = user_sessions.get(chat_id, {})
    session["mode"] = "main"
    user_sessions[chat_id] = session
    await update.message.reply_text(
        (
            f"{i18n.t(session, 'bot_title')}\n\n"
            f"{i18n.t(session, 'choose_mode')}\n"
            f"1. {i18n.t(session, 'mode_learning')}\n"
            f"2. {i18n.t(session, 'mode_tts')}"
        ),
        reply_markup=build_main_menu(session),
    )


async def handle_learning_mode(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    session = user_sessions.get(chat_id, {})
    session["mode"] = "learning"
    user_sessions[chat_id] = session
    context.chat_data["lang"] = session.get("lang", i18n.LANG_AZ)
    await learning_module.start_learning(update, context)


async def handle_tts_mode(update: Update):
    chat_id = update.effective_chat.id
    session = user_sessions.get(chat_id, {})
    session["mode"] = "tts"
    tts_module.prepare_tts_session(session)
    user_sessions[chat_id] = session
    await update.message.reply_text(
        i18n.t(session, "tts_mode_selected"),
        reply_markup=tts_module.build_tts_menu(session),
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (update.message.text or "").strip()
    chat_id = update.effective_chat.id
    session = user_sessions.get(chat_id, {"mode": "main"})
    if session.get("admin_authenticated") and not admin_access_module.is_admin_authenticated(session):
        session.clear()
        session["mode"] = "main"
        user_sessions[chat_id] = session
        await update.message.reply_text(i18n.t(session, "admin_session_expired"))
        return
    if session.get("admin_authenticated"):
        current_admin_user = admin_access_module.db_service.get_effective_admin_user(update.effective_user.id)
        if not current_admin_user:
            session.clear()
            session["mode"] = "main"
            user_sessions[chat_id] = session
            await update.message.reply_text(i18n.t(session, "admin_revoked"))
            return
        session["admin_role"] = current_admin_user.get("role", session.get("admin_role", "admin"))
        session["admin_expires_at"] = admin_access_module.admin_auth_service.admin_session_expires_at()
    logger.info("Text received from chat_id=%s mode=%s text=%s", chat_id, session["mode"], text)

    selected_lang = i18n.language_from_text(text)
    if session.get("mode") == "language_selection":
        if not selected_lang:
            await update.message.reply_text(
                i18n.t(session, "language_prompt"),
                reply_markup=i18n.build_language_menu(),
            )
            return
        session["lang"] = selected_lang
        session["mode"] = "main"
        user_sessions[chat_id] = session
        context.chat_data["lang"] = selected_lang
        await update.message.reply_text(
            i18n.t(session, "language_selected_az" if selected_lang == i18n.LANG_AZ else "language_selected_en")
        )
        await show_main_menu(update)
        return

    if text == i18n.t(session, "mode_back"):
        await show_main_menu(update)
        return

    if text == i18n.t(session, "mode_learning"):
        await handle_learning_mode(update, context)
        return

    if text == i18n.t(session, "mode_tts"):
        await handle_tts_mode(update)
        return

    if await admin_access_module.handle_admin_auth_text(update, context, session):
        return

    if session.get("admin_authenticated") and session.get("mode", "").startswith("admin_"):
        handled = await admin_panel_module.handle_admin_panel_text(update, context, session)
        if handled:
            return

    if session["mode"] == "learning":
        await learning_module.handle_learning_text(update, context)
        return

    if session["mode"] == "admin_review":
        handled = await admin_review_module.handle_review_action(update, context, session)
        if handled:
            return

    if session["mode"] == "admin_tx_review":
        handled = await admin_review_module.handle_tx_review_action(update, context, session)
        if handled:
            return

    if session["mode"] == "tts":
        choice_message = tts_module.apply_voice_choice(session, text)
        if choice_message:
            await update.message.reply_text(
                choice_message,
                reply_markup=tts_module.build_tts_menu(session),
            )
            return

        await tts_module.synthesize_and_reply(update, text, session, tts_module.build_tts_menu(session))
        return

    await update.message.reply_text(
        i18n.t(session, "use_menu_message"),
        reply_markup=build_main_menu(session),
    )


async def handle_voice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    session = user_sessions.get(chat_id, {"mode": "main"})
    logger.info("Voice received from chat_id=%s mode=%s", chat_id, session["mode"])

    if session["mode"] != "learning":
        await update.message.reply_text(
            i18n.t(session, "voice_only_learning"),
            reply_markup=build_main_menu(session),
        )
        return

    await update.message.reply_text(
        i18n.t(session, "learning_mode_active"),
        reply_markup=build_sub_menu(session),
    )
    await learning_module.handle_learning_voice(update, context)


async def on_startup(application: Application):
    me = await application.bot.get_me()
    logger.info("Unified bot started as @%s (%s)", me.username, me.first_name)
    # Register the `/` command menu so admins can tap instead of typing.
    await application.bot.set_my_commands(
        [
            BotCommand("menu", "Menyu / Menu"),
            BotCommand("admin", "Admin panel"),
            BotCommand("admin_logout", "Admin logout"),
            BotCommand("admin_reset", "Reset admin PIN"),
            BotCommand("ping", "Online yoxla / Ping"),
        ]
    )


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE):
    logger.exception("Unhandled bot error: %s", context.error)


async def admin_entry(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    session = user_sessions.get(chat_id, {"mode": "main"})
    user_sessions[chat_id] = session
    # Still logged in and the account is still an active admin → reopen the panel
    # without asking for the PIN again (session slides for ADMIN_SESSION_MINUTES).
    if admin_access_module.is_admin_authenticated(session) and admin_access_module.db_service.get_effective_admin_user(
        update.effective_user.id
    ):
        session["admin_expires_at"] = admin_access_module.admin_auth_service.admin_session_expires_at()
        admin_panel_module.set_admin_state(session, admin_panel_module.STATE_PANEL)
        await admin_panel_module.show_admin_home(update, session)
        return
    await admin_access_module.start_admin_login(update, context, session)


async def admin_logout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    session = user_sessions.get(chat_id, {})
    session.clear()
    session["mode"] = "main"
    user_sessions[chat_id] = session
    await update.message.reply_text(i18n.t(session, "admin_logout"), reply_markup=build_main_menu(session))


async def admin_reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    session = user_sessions.get(chat_id, {"mode": "main"})
    user_sessions[chat_id] = session
    await admin_access_module.start_admin_reset(update, context, session)


from telegram.request import HTTPXRequest

def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN or TELEGRAM_TOKEN is missing in the root .env file.")

    request = HTTPXRequest(connect_timeout=30.0, read_timeout=30.0)
    application = Application.builder().token(BOT_TOKEN).request(request).post_init(on_startup).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("menu", menu))
    application.add_handler(CommandHandler("ping", ping))
    application.add_handler(CommandHandler("admin", admin_entry))
    application.add_handler(CommandHandler("admin_logout", admin_logout))
    application.add_handler(CommandHandler("admin_reset", admin_reset))
    application.add_handler(MessageHandler(filters.VOICE, handle_voice))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    application.add_error_handler(on_error)

    print("Unified Telegram bot skeleton is running...")
    application.run_polling(bootstrap_retries=5)



if __name__ == "__main__":
    main()
