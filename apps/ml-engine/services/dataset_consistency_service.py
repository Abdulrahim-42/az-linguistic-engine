import json
from pathlib import Path

from pydub import AudioSegment
from psycopg.rows import dict_row

from services.config import DB_CONFIG, DB_PASSWORD
import psycopg


def get_db_connection():
    config = dict(DB_CONFIG)
    if DB_PASSWORD:
        config["password"] = DB_PASSWORD
    return psycopg.connect(**config, row_factory=dict_row)


def configure_ffmpeg():
    ffmpeg_bin = (
        Path(
            "C:/Users/ASUS/AppData/Local/Microsoft/WinGet/Packages/"
            "Gyan.FFmpeg.Shared_Microsoft.Winget.Source_8wekyb3d8bbwe/"
            "ffmpeg-8.1-full_build-shared/bin/ffmpeg.exe"
        )
    )
    ffprobe_bin = ffmpeg_bin.with_name("ffprobe.exe")

    try:
        if ffmpeg_bin.exists():
            AudioSegment.converter = str(ffmpeg_bin)
            AudioSegment.ffmpeg = str(ffmpeg_bin)
        if ffprobe_bin.exists():
            AudioSegment.ffprobe = str(ffprobe_bin)
    except PermissionError:
        # Keep the existing PATH-based ffmpeg resolution if the shared WinGet path
        # is not directly inspectable in the current shell.
        return


def list_missing_processed_submissions(gender: str | None = None):
    params = []
    gender_filter = ""
    if gender:
        gender_filter = "AND u.gender = %s"
        params.append(gender.strip().lower())

    query = f"""
        SELECT
            s.id AS submission_id,
            s.status AS submission_status,
            s.prompt_text,
            s.raw_path,
            s.processed_path,
            s.created_at,
            u.speaker_id,
            u.gender,
            pj.id AS processing_job_id,
            pj.status AS processing_status,
            pj.error_message,
            pj.payload
        FROM submissions s
        JOIN users u ON u.id = s.user_id
        LEFT JOIN LATERAL (
            SELECT *
            FROM processing_jobs pj
            WHERE pj.submission_id = s.id
            ORDER BY pj.id DESC
            LIMIT 1
        ) pj ON TRUE
        WHERE s.status = 'approved'
          {gender_filter}
        ORDER BY s.id ASC
    """

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            rows = cur.fetchall() or []

    missing = []
    for row in rows:
        processed_path = row.get("processed_path")
        if processed_path and Path(processed_path).exists():
            continue
        row["raw_exists"] = bool(row.get("raw_path")) and Path(row["raw_path"]).exists()
        row["processed_exists"] = bool(processed_path) and Path(processed_path).exists()
        missing.append(row)
    return missing


def rebuild_processed_audio(raw_path: str, processed_path: str):
    configure_ffmpeg()
    raw_file = Path(raw_path)
    processed_file = Path(processed_path)
    processed_file.parent.mkdir(parents=True, exist_ok=True)

    audio = AudioSegment.from_file(str(raw_file), format="ogg")
    audio = audio.set_frame_rate(22050).set_channels(1)
    audio.export(str(processed_file), format="wav")
    return str(processed_file)


def mark_submission_status(submission_id: int, status: str, reason: str | None = None):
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
            submission_row = cur.fetchone()
            cur.execute(
                """
                UPDATE processing_jobs
                SET payload = COALESCE(payload, '{}'::jsonb) || %s::jsonb,
                    updated_at = CURRENT_TIMESTAMP
                WHERE submission_id = %s
                """,
                (
                    json.dumps(
                        {
                            "consistency_status": status,
                            "consistency_reason": reason,
                        }
                    ),
                    submission_id,
                ),
            )
    return submission_row


def repair_missing_processed_submissions(gender: str | None = None):
    missing = list_missing_processed_submissions(gender=gender)
    repaired = []
    needs_reprocessing = []
    invalid_missing_processed = []

    for row in missing:
        submission_id = row["submission_id"]
        raw_path = row.get("raw_path")
        processed_path = row.get("processed_path")
        raw_exists = bool(raw_path) and Path(raw_path).exists()

        if raw_exists and processed_path:
            rebuilt_path = rebuild_processed_audio(raw_path, processed_path)
            repaired.append(
                {
                    "submission_id": submission_id,
                    "speaker_id": row.get("speaker_id"),
                    "processed_path": rebuilt_path,
                    "action": "rebuilt_processed_audio",
                }
            )
            continue

        if raw_exists:
            mark_submission_status(
                submission_id,
                "needs_reprocessing",
                "raw audio exists but processed_path is missing or invalid",
            )
            needs_reprocessing.append(
                {
                    "submission_id": submission_id,
                    "speaker_id": row.get("speaker_id"),
                    "action": "needs_reprocessing",
                }
            )
            continue

        mark_submission_status(
            submission_id,
            "invalid_missing_processed",
            "approved submission has no recoverable raw or processed audio",
        )
        invalid_missing_processed.append(
            {
                "submission_id": submission_id,
                "speaker_id": row.get("speaker_id"),
                "action": "invalid_missing_processed",
            }
        )

    return {
        "gender": gender,
        "missing_count": len(missing),
        "repaired_count": len(repaired),
        "needs_reprocessing_count": len(needs_reprocessing),
        "invalid_missing_processed_count": len(invalid_missing_processed),
        "repaired": repaired,
        "needs_reprocessing": needs_reprocessing,
        "invalid_missing_processed": invalid_missing_processed,
    }
