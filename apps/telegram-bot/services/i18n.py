from telegram import ReplyKeyboardMarkup


LANG_AZ = "az"
LANG_EN = "en"

BTN_LANG_AZ = "Azərbaycan dili"
BTN_LANG_EN = "English"


TRANSLATIONS = {
    "language_prompt": {
        LANG_AZ: "Dil seçin.",
        LANG_EN: "Choose your language.",
    },
    "language_selected_az": {
        LANG_AZ: "Azərbaycan dili seçildi.",
        LANG_EN: "Azerbaijani selected.",
    },
    "language_selected_en": {
        LANG_AZ: "İngilis dili seçildi.",
        LANG_EN: "English selected.",
    },
    "bot_title": {
        LANG_AZ: "Vahid Azərbaycan Nitq Botu",
        LANG_EN: "Unified Azerbaijani Speech Bot",
    },
    "choose_mode": {
        LANG_AZ: "Rejim seçin:",
        LANG_EN: "Choose a mode:",
    },
    "mode_learning": {
        LANG_AZ: "Machine Learning / Nitq Öyrənmə",
        LANG_EN: "Machine Learning / Speech Learning",
    },
    "mode_tts": {
        LANG_AZ: "Mətndən Səsə",
        LANG_EN: "Text to Speech",
    },
    "mode_back": {
        LANG_AZ: "Əsas Menyuya Qayıt",
        LANG_EN: "Back to Main Menu",
    },
    "ping_online": {
        LANG_AZ: "Bot aktivdir.",
        LANG_EN: "Bot is online.",
    },
    "main_menu_active": {
        LANG_AZ: "Əsas menyu aktivdir. Növbəti addımı seçin.",
        LANG_EN: "Main menu is active. Choose the next action.",
    },
    "use_menu_message": {
        LANG_AZ: "Menyudan iki əsas rejimdən birini seçin.",
        LANG_EN: "Use the menu to choose one of the two main modes.",
    },
    "voice_only_learning": {
        LANG_AZ: "Səsli mesajlar yalnız Machine Learning / Nitq Öyrənmə rejimində qəbul olunur.",
        LANG_EN: "Voice messages are only accepted in Machine Learning / Speech Learning mode.",
    },
    "learning_mode_active": {
        LANG_AZ: "Öyrənmə rejimi aktivdir.\nSəsiniz learning pipeline tərəfindən emal olunur.",
        LANG_EN: "Learning mode is active.\nYour voice is being processed by the learning pipeline.",
    },
    "tts_mode_selected": {
        LANG_AZ: "Mətndən Səsə rejimi seçildi.\n\nSəs profilini seçin və Azərbaycan dilində mətn göndərin.\nBot sintez olunmuş səsi ML engine-dən istəyəcək.",
        LANG_EN: "Text to Speech mode selected.\n\nChoose a voice profile and send Azerbaijani text.\nThe bot will request synthesized speech from the ML engine.",
    },
    "admin_session_expired": {
        LANG_AZ: "Admin sessiyasının vaxtı bitdi. Yenidən /admin yazın.",
        LANG_EN: "Admin session expired. Send /admin again.",
    },
    "admin_revoked": {
        LANG_AZ: "Admin səlahiyyətiniz dayandırıldı. Siz admin paneldən çıxarıldınız.",
        LANG_EN: "Your admin access was revoked. You were logged out of the admin panel.",
    },
    "admin_logout": {
        LANG_AZ: "Admin sessiyası bağlandı.",
        LANG_EN: "Admin session closed.",
    },
    "learning_blocked": {
        LANG_AZ: "Hesabınız məlumat toplama üçün bloklanıb. Zəhmət olmasa adminlə əlaqə saxlayın.",
        LANG_EN: "Your account is blocked for data collection. Please contact an admin.",
    },
    "learning_registered": {
        LANG_AZ: "Salam {first_name}! Sən artıq qeydiyyatdan keçmisən. Profilin {gender} olaraq qalır. Davam edək.",
        LANG_EN: "Hello {first_name}! You are already registered. Your profile stays {gender}. Let's continue.",
    },
    "learning_intro": {
        LANG_AZ: "Salam, {first_name}!\n\nMən Azərbaycan dili səs toplama botuyam.\nZəhmət olmasa cinsinizi seçin.\nBu seçim sonradan dataset keyfiyyəti üçün sabit qalacaq.",
        LANG_EN: "Hello, {first_name}!\n\nI am an Azerbaijani speech collection bot.\nPlease choose your gender.\nThis selection will stay fixed for dataset quality later.",
    },
    "choose_gender": {
        LANG_AZ: "Zəhmət olmasa düymələrdən istifadə edərək cinsinizi seçin.",
        LANG_EN: "Please choose your gender using the buttons.",
    },
    "gender_male": {
        LANG_AZ: "Kişi",
        LANG_EN: "Male",
    },
    "gender_female": {
        LANG_AZ: "Qadın",
        LANG_EN: "Female",
    },
    "registration_complete": {
        LANG_AZ: "Qeydiyyat tamamlandı. Siz {gender} kimi qeyd olundunuz.\nZəhmət olmasa yalnız öz səsinizlə, sakit mühitdə və aydın formada oxuyun.",
        LANG_EN: "Registration completed. You were registered as {gender}.\nPlease use only your own voice, in a quiet environment, and speak clearly.",
    },
    "all_sentences_done": {
        LANG_AZ: "Təbriklər! Bütün cümlələri oxudunuz.",
        LANG_EN: "Congratulations! You finished all sentences.",
    },
    "read_sentence": {
        LANG_AZ: "Oxuyun:\n\nStop >>> {sentence} <<< End\n\nQayda: səs {min_seconds}-{max_seconds} saniyə aralığında olsun, mikrofona yaxın və aydın danışın.",
        LANG_EN: "Read this:\n\nStop >>> {sentence} <<< End\n\nRule: your voice should be between {min_seconds}-{max_seconds} seconds, close to the microphone, and clear.",
    },
    "send_voice_prompt": {
        LANG_AZ: "Zəhmət olmasa mətni oxuyub səsli mesaj göndərin.",
        LANG_EN: "Please read the text and send a voice message.",
    },
    "voice_too_short": {
        LANG_AZ: "Səs çox qısadır. Zəhmət olmasa cümləni tam və aydın şəkildə yenidən göndərin.",
        LANG_EN: "The voice message is too short. Please send the full sentence clearly again.",
    },
    "voice_too_long": {
        LANG_AZ: "Səs çox uzundur. Zəhmət olmasa yalnız göstərilən cümləni oxuyub yenidən göndərin.",
        LANG_EN: "The voice message is too long. Please read only the shown sentence and send it again.",
    },
    "voice_processing_error": {
        LANG_AZ: "Səs faylı emal edilərkən xəta oldu.\nError: {error}",
        LANG_EN: "An error occurred while processing the voice file.\nError: {error}",
    },
    "db_write_problem": {
        LANG_AZ: "Səs qəbul edildi, amma database yazılışında problem oldu.",
        LANG_EN: "The voice was received, but there was a database write problem.",
    },
    "repeat_sentence": {
        LANG_AZ: "Eyni cümləni yenidən oxuyub göndərə bilərsiniz.",
        LANG_EN: "You can read and send the same sentence again.",
    },
    "learning_blocked_voice": {
        LANG_AZ: "Hesabınız bloklandığı üçün yeni səs qəbul edilmir.",
        LANG_EN: "New voice messages are not accepted because your account is blocked.",
    },
    "all_finished_user": {
        LANG_AZ: "Siz artıq bütün cümlələri bitirmisiniz.",
        LANG_EN: "You have already finished all sentences.",
    },
    "female_voice": {
        LANG_AZ: "Qadın Səsi",
        LANG_EN: "Female Voice",
    },
    "male_voice": {
        LANG_AZ: "Kişi Səsi",
        LANG_EN: "Male Voice",
    },
    "tts_selected_female": {
        LANG_AZ: "Qadın səsi seçildi. Sintez üçün Azərbaycan dilində mətn göndərin.",
        LANG_EN: "Female voice selected. Send Azerbaijani text for synthesis.",
    },
    "tts_selected_male": {
        LANG_AZ: "Kişi səsi seçildi. Sintez üçün Azərbaycan dilində mətn göndərin.",
        LANG_EN: "Male voice selected. Send Azerbaijani text for synthesis.",
    },
    "tts_request_failed": {
        LANG_AZ: "ML engine sorğusu uğursuz oldu: {error}",
        LANG_EN: "ML engine request failed: {error}",
    },
    "tts_error": {
        LANG_AZ: "TTS audio yarada bilmədi. Error: {error}",
        LANG_EN: "TTS could not generate audio. Error: {error}",
    },
    "tts_caption": {
        LANG_AZ: "TTS `{engine}` mühərriki ilə yaradıldı.\nProfil: `{profile}`",
        LANG_EN: "TTS generated with `{engine}` engine.\nProfile: `{profile}`",
    },
    "tts_send_another": {
        LANG_AZ: "Başqa bir Azərbaycan dilində cümlə göndərin və ya səs profilini dəyişin.",
        LANG_EN: "Send another Azerbaijani sentence or switch the voice profile.",
    },
}


def get_lang(session: dict | None):
    if not session:
        return LANG_AZ
    return session.get("lang") or LANG_AZ


def t(session: dict | None, key: str, **kwargs):
    lang = get_lang(session)
    template = TRANSLATIONS.get(key, {}).get(lang) or TRANSLATIONS.get(key, {}).get(LANG_AZ) or key
    return template.format(**kwargs)


def language_from_text(text: str | None):
    if text == BTN_LANG_EN:
        return LANG_EN
    if text == BTN_LANG_AZ:
        return LANG_AZ
    return None


def build_language_menu():
    return ReplyKeyboardMarkup(
        [
            [BTN_LANG_AZ],
            [BTN_LANG_EN],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def gender_button(lang: str, gender: str):
    if gender == "male":
        return TRANSLATIONS["gender_male"][lang]
    if gender == "female":
        return TRANSLATIONS["gender_female"][lang]
    return gender or ""


def gender_from_text(text: str | None):
    if text in {
        TRANSLATIONS["gender_male"][LANG_AZ],
        TRANSLATIONS["gender_male"][LANG_EN],
    }:
        return "male"
    if text in {
        TRANSLATIONS["gender_female"][LANG_AZ],
        TRANSLATIONS["gender_female"][LANG_EN],
    }:
        return "female"
    return None


def gender_label(lang: str, gender: str):
    if gender == "male":
        return "KİŞİ" if lang == LANG_AZ else "MALE"
    if gender == "female":
        return "QADIN" if lang == LANG_AZ else "FEMALE"
    return (gender or "").upper()
