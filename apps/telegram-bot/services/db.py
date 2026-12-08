import logging
import psycopg
from psycopg.types.json import Json
from psycopg.rows import dict_row

from services.config import (
    DB_CONFIG,
    DB_PASSWORD,
    DATASET_DIR,
    STORAGE_BACKEND,
    ADMIN_TELEGRAM_IDS,
    SUPER_ADMIN_TELEGRAM_IDS,
)


logger = logging.getLogger(__name__)


def get_db_connection():
    config = dict(DB_CONFIG)
    if DB_PASSWORD:
        config["password"] = DB_PASSWORD
    return psycopg.connect(**config, row_factory=dict_row)


def upsert_user_in_db(user, gender, speaker_id):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO users (
                        telegram_user_id,
                        speaker_id,
                        username,
                        first_name,
                        gender
                    )
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (telegram_user_id)
                    DO UPDATE SET
                        speaker_id = EXCLUDED.speaker_id,
                        username = EXCLUDED.username,
                        first_name = EXCLUDED.first_name,
                        gender = EXCLUDED.gender
                    RETURNING id
                    """,
                    (user.id, speaker_id, user.username, user.first_name, gender),
                )
                row = cur.fetchone()
                return row["id"] if row else None
    except Exception as exc:
        logger.error("PostgreSQL user upsert failed: %s", exc)
        return None


def get_prompt_id(sentence_text):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id FROM prompts WHERE prompt_text = %s LIMIT 1",
                    (sentence_text,),
                )
                row = cur.fetchone()
                if row:
                    return row["id"]

                cur.execute(
                    "INSERT INTO prompts (prompt_text) VALUES (%s) RETURNING id",
                    (sentence_text,),
                )
                created = cur.fetchone()
                return created["id"] if created else None
    except Exception as exc:
        logger.error("PostgreSQL prompt lookup failed: %s", exc)
        return None


def insert_submission(user, speaker_id, gender, sentence_text, raw_path, processed_path, audio_url):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id FROM users WHERE telegram_user_id = %s LIMIT 1",
                    (user.id,),
                )
                user_row = cur.fetchone()
                user_db_id = user_row["id"] if user_row else upsert_user_in_db(user, gender, speaker_id)
                prompt_id = get_prompt_id(sentence_text)

                if user_db_id is None:
                    return None

                cur.execute(
                    """
                    INSERT INTO submissions (
                        user_id,
                        prompt_id,
                        prompt_text,
                        storage_backend,
                        storage_root,
                        raw_path,
                        processed_path,
                        audio_url,
                        status
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (
                        user_db_id,
                        prompt_id,
                        sentence_text,
                        STORAGE_BACKEND,
                        DATASET_DIR,
                        raw_path,
                        processed_path,
                        audio_url,
                        "collected",
                    ),
                )
                created = cur.fetchone()
                submission_id = created["id"] if created else None

                if submission_id is not None:
                    cur.execute(
                        """
                        INSERT INTO processing_jobs (
                            submission_id,
                            job_type,
                            status,
                            priority,
                            payload
                        )
                        VALUES (%s, %s, %s, %s, %s::jsonb)
                        """,
                        (
                            submission_id,
                            "preprocessing",
                            "pending",
                            100,
                            Json({}),
                        ),
                    )

                return submission_id

    except Exception as exc:
        logger.error("PostgreSQL submission insert failed: %s", exc)
        return None


def get_next_review_submission():
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        s.id,
                        s.prompt_text,
                        s.raw_path,
                        s.processed_path,
                        s.raw_file_id,
                        s.processed_file_id,
                        s.gemini_transcript,
                        s.transcript_status,
                        s.status,
                        s.created_at,
                        u.speaker_id,
                        u.gender,
                        pj.payload,
                        pj.error_message
                    FROM submissions s
                    JOIN users u ON u.id = s.user_id
                    LEFT JOIN processing_jobs pj
                        ON pj.submission_id = s.id
                    WHERE s.status = 'needs_review'
                    ORDER BY s.id DESC, pj.id DESC
                    LIMIT 1
                    """
                )
                return cur.fetchone()
    except Exception as exc:
        logger.error("PostgreSQL review lookup failed: %s", exc)
        return None


def set_submission_file_ids(submission_id, raw_file_id, processed_file_id):
    """Store Telegram file_ids after audio was moved to the storage channel."""
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE submissions
                    SET raw_file_id = %s,
                        processed_file_id = %s
                    WHERE id = %s
                    RETURNING id
                    """,
                    (raw_file_id, processed_file_id, submission_id),
                )
                row = cur.fetchone()
                return row
    except Exception as exc:
        logger.error("PostgreSQL file_id update failed: %s", exc)
        return None


def set_submission_transcript(submission_id, transcript, status="unverified_gemini"):
    """Store a Gemini candidate transcript (sovereignty §8 — human verify still required)."""
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE submissions
                    SET gemini_transcript = %s,
                        transcript_status = %s
                    WHERE id = %s
                    RETURNING id
                    """,
                    (transcript, status, submission_id),
                )
                row = cur.fetchone()
                return row
    except Exception as exc:
        logger.error("PostgreSQL transcript update failed: %s", exc)
        return None


def verify_submission_transcript(submission_id):
    """Mark a Gemini candidate transcript as human-verified (approve action, §8)."""
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE submissions
                    SET transcript_status = 'verified_human'
                    WHERE id = %s AND gemini_transcript IS NOT NULL
                    RETURNING id
                    """,
                    (submission_id,),
                )
                return cur.fetchone()
    except Exception as exc:
        logger.error("PostgreSQL transcript verify failed: %s", exc)
        return None


def set_submission_review_status(submission_id, status):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE submissions
                    SET status = %s
                    WHERE id = %s
                    RETURNING id, status
                    """,
                    (status, submission_id),
                )
                row = cur.fetchone()
                return row
    except Exception as exc:
        logger.error("PostgreSQL review status update failed: %s", exc)
        return None


def get_admin_user(telegram_user_id):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        telegram_user_id,
                        username,
                        first_name,
                        password_hash,
                        password_salt,
                        role,
                        is_active,
                        failed_attempts,
                        locked_until
                    FROM admin_users
                    WHERE telegram_user_id = %s
                    LIMIT 1
                    """,
                    (telegram_user_id,),
                )
                row = cur.fetchone()
                if row:
                    row["is_protected_super_admin"] = telegram_user_id in SUPER_ADMIN_TELEGRAM_IDS
                    row["is_whitelisted_admin"] = (
                        telegram_user_id in ADMIN_TELEGRAM_IDS or telegram_user_id in SUPER_ADMIN_TELEGRAM_IDS
                    )
                return row
    except Exception as exc:
        logger.error("PostgreSQL admin user lookup failed: %s", exc)
        return None


def get_effective_admin_user(telegram_user_id):
    admin_user = get_admin_user(telegram_user_id)
    if not admin_user:
        return None
    if not admin_user.get("is_active"):
        return None
    if admin_user.get("role") not in {"admin", "super_admin"}:
        return None
    return admin_user


def ensure_admin_user(user):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                is_protected_super_admin = user.id in SUPER_ADMIN_TELEGRAM_IDS
                role = "super_admin" if is_protected_super_admin else "admin"
                cur.execute(
                    """
                    INSERT INTO admin_users (
                        telegram_user_id,
                        username,
                        first_name,
                        role,
                        is_active
                    )
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (telegram_user_id)
                    DO UPDATE SET
                        username = EXCLUDED.username,
                        first_name = EXCLUDED.first_name,
                        role = CASE
                            WHEN admin_users.telegram_user_id = ANY(%s) THEN 'super_admin'
                            ELSE admin_users.role
                        END,
                        is_active = CASE
                            WHEN admin_users.telegram_user_id = ANY(%s) THEN TRUE
                            ELSE admin_users.is_active
                        END,
                        updated_at = CURRENT_TIMESTAMP
                    RETURNING telegram_user_id, role, is_active
                    """,
                    (
                        user.id,
                        user.username,
                        user.first_name,
                        role,
                        True if is_protected_super_admin else True,
                        list(SUPER_ADMIN_TELEGRAM_IDS),
                        list(SUPER_ADMIN_TELEGRAM_IDS),
                    ),
                )
                return cur.fetchone()
    except Exception as exc:
        logger.error("PostgreSQL admin user ensure failed: %s", exc)
        return None


def set_admin_pin(telegram_user_id, password_hash, password_salt):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE admin_users
                    SET password_hash = %s,
                        password_salt = %s,
                        failed_attempts = 0,
                        locked_until = NULL,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE telegram_user_id = %s
                    RETURNING telegram_user_id
                    """,
                    (password_hash, password_salt, telegram_user_id),
                )
                return cur.fetchone()
    except Exception as exc:
        logger.error("PostgreSQL admin pin update failed: %s", exc)
        return None


def update_admin_login_failure(telegram_user_id, failed_attempts, locked_until=None):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE admin_users
                    SET failed_attempts = %s,
                        locked_until = %s,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE telegram_user_id = %s
                    RETURNING telegram_user_id
                    """,
                    (failed_attempts, locked_until, telegram_user_id),
                )
                return cur.fetchone()
    except Exception as exc:
        logger.error("PostgreSQL admin failure update failed: %s", exc)
        return None


def reset_admin_login_failures(telegram_user_id):
    return update_admin_login_failure(telegram_user_id, 0, None)


def get_next_manageable_user(current_user_id=None, include_privileged=False):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                privilege_filter = ""
                params = []
                if not include_privileged:
                    privilege_filter = """
                        AND (
                            au.telegram_user_id IS NULL
                            OR au.is_active = FALSE
                            OR au.role = 'user'
                        )
                    """
                if current_user_id:
                    cur.execute(
                        f"""
                        SELECT
                            u.id,
                            u.telegram_user_id,
                            u.speaker_id,
                            u.username,
                            u.first_name,
                            u.gender,
                            u.is_blocked,
                            u.blocked_reason
                        FROM users u
                        LEFT JOIN admin_users au
                            ON au.telegram_user_id = u.telegram_user_id
                        WHERE u.id < %s
                        {privilege_filter}
                        ORDER BY u.id DESC
                        LIMIT 1
                        """,
                        [current_user_id, *params],
                    )
                else:
                    cur.execute(
                        f"""
                        SELECT
                            u.id,
                            u.telegram_user_id,
                            u.speaker_id,
                            u.username,
                            u.first_name,
                            u.gender,
                            u.is_blocked,
                            u.blocked_reason
                        FROM users u
                        LEFT JOIN admin_users au
                            ON au.telegram_user_id = u.telegram_user_id
                        WHERE 1 = 1
                        {privilege_filter}
                        ORDER BY u.id DESC
                        LIMIT 1
                        """
                    )
                return cur.fetchone()
    except Exception as exc:
        logger.error("PostgreSQL manageable user lookup failed: %s", exc)
        return None


def set_user_block_status(user_db_id, is_blocked, reason):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE users
                    SET is_blocked = %s,
                        blocked_reason = %s,
                        blocked_at = CASE WHEN %s THEN CURRENT_TIMESTAMP ELSE NULL END
                    WHERE id = %s
                    RETURNING id, is_blocked
                    """,
                    (is_blocked, reason, is_blocked, user_db_id),
                )
                return cur.fetchone()
    except Exception as exc:
        logger.error("PostgreSQL user block update failed: %s", exc)
        return None


def get_next_admin_user(current_tg_id=None):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                if current_tg_id:
                    cur.execute(
                        """
                        SELECT telegram_user_id, username, first_name, role, is_active
                        FROM admin_users
                        WHERE telegram_user_id < %s
                        ORDER BY telegram_user_id DESC
                        LIMIT 1
                        """,
                        (current_tg_id,),
                    )
                else:
                    cur.execute(
                        """
                        SELECT telegram_user_id, username, first_name, role, is_active
                        FROM admin_users
                        ORDER BY telegram_user_id DESC
                        LIMIT 1
                        """
                    )
                row = cur.fetchone()
                if row:
                    tg_id = row["telegram_user_id"]
                    row["is_protected_super_admin"] = tg_id in SUPER_ADMIN_TELEGRAM_IDS
                    row["is_whitelisted_admin"] = (
                        tg_id in ADMIN_TELEGRAM_IDS or tg_id in SUPER_ADMIN_TELEGRAM_IDS
                    )
                return row
    except Exception as exc:
        logger.error("PostgreSQL admin list lookup failed: %s", exc)
        return None


def set_admin_role(telegram_user_id, role):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                target_role = "super_admin" if telegram_user_id in SUPER_ADMIN_TELEGRAM_IDS else role
                is_active = target_role != "user"
                cur.execute(
                    """
                    INSERT INTO admin_users (
                        telegram_user_id,
                        username,
                        first_name,
                        role,
                        is_active
                    )
                    SELECT
                        u.telegram_user_id,
                        u.username,
                        u.first_name,
                        %s,
                        %s
                    FROM users u
                    WHERE u.telegram_user_id = %s
                    ON CONFLICT (telegram_user_id)
                    DO UPDATE SET
                        role = EXCLUDED.role,
                        is_active = EXCLUDED.is_active,
                        username = COALESCE(EXCLUDED.username, admin_users.username),
                        first_name = COALESCE(EXCLUDED.first_name, admin_users.first_name),
                        updated_at = CURRENT_TIMESTAMP
                    RETURNING telegram_user_id, role, is_active
                    """,
                    (target_role, is_active, telegram_user_id),
                )
                return cur.fetchone()
    except Exception as exc:
        logger.error("PostgreSQL admin role update failed: %s", exc)
        return None


def get_user_by_telegram_id(telegram_user_id):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, telegram_user_id, speaker_id, username, first_name, gender, is_blocked, blocked_reason
                    FROM users
                    WHERE telegram_user_id = %s
                    LIMIT 1
                    """,
                    (telegram_user_id,),
                )
                return cur.fetchone()
    except Exception as exc:
        logger.error("PostgreSQL user by telegram id lookup failed: %s", exc)
        return None


def get_user_by_db_id(user_db_id):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, telegram_user_id, speaker_id, username, first_name, gender, is_blocked, blocked_reason
                    FROM users
                    WHERE id = %s
                    LIMIT 1
                    """,
                    (user_db_id,),
                )
                return cur.fetchone()
    except Exception as exc:
        logger.error("PostgreSQL user by db id lookup failed: %s", exc)
        return None
