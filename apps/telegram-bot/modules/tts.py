import base64
import io
import logging

import requests
from telegram import ReplyKeyboardMarkup

from services.config import ML_ENGINE_URL
from services import i18n


logger = logging.getLogger(__name__)

PROFILE_FEMALE = "default_female"
PROFILE_MALE = "default_male"
def prepare_tts_session(session):
    session.setdefault("tts_voice", "female")
    session.setdefault("tts_profile", PROFILE_FEMALE)
    session.pop("tts_profile_buttons", None)
    return session


def build_tts_menu(session):
    rows = [
        [i18n.t(session, "female_voice"), i18n.t(session, "male_voice")],
    ]
    rows.append([i18n.t(session, "mode_back")])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def apply_voice_choice(session, text):
    if text == i18n.t(session, "female_voice"):
        session["tts_voice"] = "female"
        session["tts_profile"] = PROFILE_FEMALE
        return i18n.t(session, "tts_selected_female")

    if text == i18n.t(session, "male_voice"):
        session["tts_voice"] = "male"
        session["tts_profile"] = PROFILE_MALE
        return i18n.t(session, "tts_selected_male")

    return None


async def synthesize_and_reply(update, text, session, reply_markup):
    voice = session.get("tts_voice", "female")
    profile_key = session.get("tts_profile", PROFILE_FEMALE)
    logger.info("Submitting TTS request to ML engine voice=%s profile=%s text=%s", voice, profile_key, text)

    try:
        response = requests.post(
            f"{ML_ENGINE_URL}/tts",
            json={
                "text": text,
                "voice": voice,
                "profile_key": profile_key,
                "speed": 1.0,
                "pitch": 1.0,
            },
            timeout=120,
        )
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        logger.exception("TTS request failed")
        await update.message.reply_text(i18n.t(session, "tts_request_failed", error=exc), reply_markup=reply_markup)
        return

    audio_base64 = payload.get("audio_base64", "")
    if not audio_base64:
        error_message = payload.get("error", "unknown error")
        await update.message.reply_text(
            i18n.t(session, "tts_error", error=error_message),
            reply_markup=reply_markup,
        )
        return

    audio_bytes = base64.b64decode(audio_base64)
    audio_stream = io.BytesIO(audio_bytes)
    audio_stream.name = f"az_speech_{voice}.wav"
    await update.message.reply_audio(
        audio=audio_stream,
        caption=i18n.t(
            session,
            "tts_caption",
            engine=payload.get("engine", "unknown"),
            profile=payload.get("profile_key", profile_key),
        ),
        parse_mode="Markdown",
    )
    await update.message.reply_text(
        i18n.t(session, "tts_send_another"),
        reply_markup=reply_markup,
    )
