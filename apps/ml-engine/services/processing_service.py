import os
from pathlib import Path

import numpy as np
import psycopg
import soundfile as sf
import webrtcvad
from psycopg.rows import dict_row
from psycopg.types.json import Json

from services.config import DB_CONFIG, DB_PASSWORD

MIN_DURATION_SECONDS = 1.0
MAX_DURATION_SECONDS = 20.0
MIN_SAMPLE_RATE = 16000
MIN_RMS = 0.003
MAX_PEAK = 0.999
MIN_VOICED_RATIO = 0.14
MAX_ZERO_CROSSING_RATE = 0.36
MAX_SPECTRAL_FLATNESS = 0.68
MIN_SPEECH_CONFIDENCE = 0.38
MIN_SPEECH_BAND_SCORE = 0.28
MIN_WEBRTC_SPEECH_RATIO = 0.16
AUTO_APPROVE_SPEECH_CONFIDENCE = 0.74
AUTO_APPROVE_SPEECH_BAND_SCORE = 0.60
AUTO_APPROVE_WEBRTC_SPEECH_RATIO = 0.58
AUTO_APPROVE_VOICED_RATIO = 0.42
VAD_SAMPLE_RATE = 16000
VAD_FRAME_MS = 30
VAD_MODE = 3


def get_db_connection():
    config = dict(DB_CONFIG)
    if DB_PASSWORD:
        config["password"] = DB_PASSWORD
    return psycopg.connect(**config, row_factory=dict_row)


def process_next_job(submission_id=None):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            if submission_id is None:
                cur.execute(
                    """
                    SELECT
                        pj.id,
                        pj.submission_id,
                        pj.job_type,
                        s.raw_path,
                        s.processed_path,
                        s.prompt_text
                    FROM processing_jobs pj
                    JOIN submissions s ON s.id = pj.submission_id
                    WHERE pj.status = 'pending'
                    ORDER BY pj.priority ASC, pj.queued_at ASC, pj.id ASC
                    LIMIT 1
                    FOR UPDATE SKIP LOCKED
                    """
                )
            else:
                cur.execute(
                    """
                    SELECT
                        pj.id,
                        pj.submission_id,
                        pj.job_type,
                        s.raw_path,
                        s.processed_path,
                        s.prompt_text
                    FROM processing_jobs pj
                    JOIN submissions s ON s.id = pj.submission_id
                    WHERE pj.status = 'pending'
                      AND pj.submission_id = %s
                    ORDER BY pj.priority ASC, pj.queued_at ASC, pj.id ASC
                    LIMIT 1
                    FOR UPDATE SKIP LOCKED
                    """,
                    (submission_id,),
                )
            job = cur.fetchone()

            if not job:
                return {
                    "status": "idle",
                    "message": "No pending processing jobs found.",
                    "submission_id": submission_id,
                }

            cur.execute(
                """
                UPDATE processing_jobs
                SET status = 'started',
                    attempts = attempts + 1,
                    started_at = CURRENT_TIMESTAMP,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = %s
                """,
                (job["id"],),
            )

            try:
                result = validate_submission(job)
                cur.execute(
                    """
                    UPDATE processing_jobs
                    SET status = 'completed',
                        payload = %s,
                        completed_at = CURRENT_TIMESTAMP,
                        updated_at = CURRENT_TIMESTAMP,
                        error_message = NULL
                    WHERE id = %s
                    """,
                    (Json(result), job["id"]),
                )
                cur.execute(
                    """
                    UPDATE submissions
                    SET status = %s
                    WHERE id = %s
                    """,
                    (result["review_status"], job["submission_id"]),
                )
                result["status"] = "completed"
                result["job_id"] = job["id"]
                result["submission_status"] = result["review_status"]
                return result
            except Exception as exc:
                cur.execute(
                    """
                    UPDATE processing_jobs
                    SET status = 'failed',
                        error_message = %s,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = %s
                    """,
                    (str(exc), job["id"]),
                )
                cur.execute(
                    """
                    UPDATE submissions
                    SET status = 'processing_failed'
                    WHERE id = %s
                    """,
                    (job["submission_id"],),
                )
                return {
                    "status": "failed",
                    "job_id": job["id"],
                    "submission_id": job["submission_id"],
                    "error": str(exc),
                }


def validate_submission(job):
    raw_path = Path(job["raw_path"])
    processed_path = Path(job["processed_path"])

    if not raw_path.exists():
        raise FileNotFoundError(f"Raw audio file not found: {raw_path}")
    if not processed_path.exists():
        raise FileNotFoundError(f"Processed audio file not found: {processed_path}")

    info = sf.info(str(processed_path))
    samples, sample_rate = sf.read(str(processed_path), always_2d=False)
    samples = np.asarray(samples, dtype=np.float32)
    if samples.ndim > 1:
        samples = np.mean(samples, axis=1)

    duration_seconds = round(info.frames / info.samplerate, 3) if info.samplerate else 0.0
    file_size_bytes = os.path.getsize(processed_path)
    peak_amplitude = float(np.max(np.abs(samples))) if np.size(samples) else 0.0
    rms_amplitude = float(np.sqrt(np.mean(np.square(samples)))) if np.size(samples) else 0.0
    voiced_ratio = compute_voiced_ratio(samples, sample_rate, rms_amplitude)
    voiced_samples = extract_voiced_samples(samples, sample_rate, rms_amplitude)
    analysis_samples = voiced_samples if voiced_samples.size else samples
    zero_crossing_rate = compute_zero_crossing_rate(analysis_samples)
    spectral_flatness = compute_spectral_flatness(analysis_samples)
    spectral_centroid = compute_spectral_centroid(analysis_samples, sample_rate)
    band_energy = compute_band_energy_profile(analysis_samples, sample_rate)
    webrtc_speech_ratio = compute_webrtc_speech_ratio(samples, sample_rate)
    speech_confidence = compute_speech_confidence(
        voiced_ratio=voiced_ratio,
        zero_crossing_rate=zero_crossing_rate,
        spectral_flatness=spectral_flatness,
    )
    speech_band_score = compute_speech_band_score(
        spectral_centroid=spectral_centroid,
        mid_band_ratio=band_energy["mid_band_ratio"],
        high_band_ratio=band_energy["high_band_ratio"],
    )
    base_metrics = {
        "raw_exists": True,
        "processed_exists": True,
        "processed_format": info.format,
        "processed_subtype": info.subtype,
        "sample_rate": info.samplerate,
        "channels": info.channels,
        "frames": info.frames,
        "duration_seconds": duration_seconds,
        "file_size_bytes": file_size_bytes,
        "rms_amplitude": round(rms_amplitude, 6),
        "peak_amplitude": round(peak_amplitude, 6),
        "voiced_ratio": round(voiced_ratio, 6),
        "zero_crossing_rate": round(zero_crossing_rate, 6),
        "spectral_flatness": round(spectral_flatness, 6),
        "spectral_centroid": round(spectral_centroid, 6),
        "low_band_ratio": round(band_energy["low_band_ratio"], 6),
        "mid_band_ratio": round(band_energy["mid_band_ratio"], 6),
        "high_band_ratio": round(band_energy["high_band_ratio"], 6),
        "speech_confidence": round(speech_confidence, 6),
        "speech_band_score": round(speech_band_score, 6),
        "webrtc_speech_ratio": round(webrtc_speech_ratio, 6),
    }

    if duration_seconds <= 0:
        return build_review_result(job, base_metrics, "rejected", "Processed audio duration is zero.")
    if duration_seconds < MIN_DURATION_SECONDS:
        return build_review_result(job, base_metrics, "rejected", f"Audio duration too short: {duration_seconds}s")
    if duration_seconds > MAX_DURATION_SECONDS:
        return build_review_result(job, base_metrics, "rejected", f"Audio duration too long: {duration_seconds}s")
    if info.samplerate < MIN_SAMPLE_RATE:
        return build_review_result(job, base_metrics, "rejected", f"Sample rate too low: {info.samplerate}")
    if info.channels != 1:
        return build_review_result(job, base_metrics, "rejected", f"Audio must be mono, got {info.channels} channels")
    if rms_amplitude < MIN_RMS:
        return build_review_result(job, base_metrics, "rejected", "Audio level too low or likely silent.")
    if peak_amplitude >= MAX_PEAK:
        return build_review_result(job, base_metrics, "rejected", "Audio is clipped or distorted.")
    if voiced_ratio < MIN_VOICED_RATIO:
        return build_review_result(job, base_metrics, "needs_review", "Audio contains too little voiced speech.")
    noise_flags = 0
    if zero_crossing_rate > MAX_ZERO_CROSSING_RATE:
        noise_flags += 1
    if spectral_flatness > MAX_SPECTRAL_FLATNESS:
        noise_flags += 1
    if speech_confidence < MIN_SPEECH_CONFIDENCE:
        noise_flags += 1

    if noise_flags >= 3 or speech_band_score < MIN_SPEECH_BAND_SCORE or webrtc_speech_ratio < MIN_WEBRTC_SPEECH_RATIO:
        review_reason = "Audio needs manual review before training."
        if webrtc_speech_ratio < MIN_WEBRTC_SPEECH_RATIO:
            review_reason = "Audio was not recognized as human speech."
        elif speech_band_score < MIN_SPEECH_BAND_SCORE:
            review_reason = "Audio sounds too noise-like for training."
        return build_review_result(job, base_metrics, "needs_review", review_reason)

    auto_approve = (
        speech_confidence >= AUTO_APPROVE_SPEECH_CONFIDENCE
        and speech_band_score >= AUTO_APPROVE_SPEECH_BAND_SCORE
        and webrtc_speech_ratio >= AUTO_APPROVE_WEBRTC_SPEECH_RATIO
        and voiced_ratio >= AUTO_APPROVE_VOICED_RATIO
    )
    if auto_approve:
        return build_review_result(job, base_metrics, "approved", None)

    return build_review_result(
        job,
        base_metrics,
        "approved",
        None,
    )


def build_review_result(job, metrics, review_status, review_reason):
    result = {
        "submission_id": job["submission_id"],
        "job_type": job["job_type"],
        "prompt_text": job["prompt_text"],
        "review_status": review_status,
        "review_reason": review_reason,
    }
    result.update(metrics)
    result["quality_status"] = review_status
    return result


def compute_voiced_ratio(samples, sample_rate, rms_amplitude):
    if samples.size == 0 or sample_rate <= 0:
        return 0.0

    frame_size = max(1, int(sample_rate * 0.02))
    frame_count = samples.size // frame_size
    if frame_count == 0:
        return 0.0

    trimmed = samples[: frame_count * frame_size]
    frames = trimmed.reshape(frame_count, frame_size)
    frame_rms = np.sqrt(np.mean(np.square(frames), axis=1))
    activity_threshold = max(MIN_RMS * 1.5, rms_amplitude * 0.35)
    return float(np.mean(frame_rms > activity_threshold))


def extract_voiced_samples(samples, sample_rate, rms_amplitude):
    if samples.size == 0 or sample_rate <= 0:
        return np.array([], dtype=np.float32)

    frame_size = max(1, int(sample_rate * 0.02))
    frame_count = samples.size // frame_size
    if frame_count == 0:
        return np.array([], dtype=np.float32)

    trimmed = samples[: frame_count * frame_size]
    frames = trimmed.reshape(frame_count, frame_size)
    frame_rms = np.sqrt(np.mean(np.square(frames), axis=1))
    activity_threshold = max(MIN_RMS * 1.5, rms_amplitude * 0.35)
    voiced_frames = frames[frame_rms > activity_threshold]
    if voiced_frames.size == 0:
        return np.array([], dtype=np.float32)
    return voiced_frames.reshape(-1)


def compute_zero_crossing_rate(samples):
    if samples.size < 2:
        return 0.0
    sign_changes = np.abs(np.diff(np.signbit(samples).astype(np.int8)))
    return float(np.mean(sign_changes))


def compute_spectral_flatness(samples):
    if samples.size == 0:
        return 1.0

    window = np.hanning(samples.size)
    spectrum = np.abs(np.fft.rfft(samples * window)) + 1e-12
    geometric_mean = float(np.exp(np.mean(np.log(spectrum))))
    arithmetic_mean = float(np.mean(spectrum))
    if arithmetic_mean == 0:
        return 1.0
    return geometric_mean / arithmetic_mean


def compute_spectral_centroid(samples, sample_rate):
    if samples.size == 0 or sample_rate <= 0:
        return 0.0

    window = np.hanning(samples.size)
    spectrum = np.abs(np.fft.rfft(samples * window)) + 1e-12
    freqs = np.fft.rfftfreq(samples.size, d=1.0 / sample_rate)
    weighted = float(np.sum(freqs * spectrum))
    total = float(np.sum(spectrum))
    if total == 0:
        return 0.0
    return weighted / total


def compute_band_energy_profile(samples, sample_rate):
    if samples.size == 0 or sample_rate <= 0:
        return {"low_band_ratio": 0.0, "mid_band_ratio": 0.0, "high_band_ratio": 1.0}

    window = np.hanning(samples.size)
    spectrum = np.abs(np.fft.rfft(samples * window)) ** 2
    freqs = np.fft.rfftfreq(samples.size, d=1.0 / sample_rate)
    total_energy = float(np.sum(spectrum)) + 1e-12

    low_band = float(np.sum(spectrum[(freqs >= 80) & (freqs < 300)]))
    mid_band = float(np.sum(spectrum[(freqs >= 300) & (freqs <= 3400)]))
    high_band = float(np.sum(spectrum[(freqs > 3400) & (freqs <= 8000)]))

    return {
        "low_band_ratio": low_band / total_energy,
        "mid_band_ratio": mid_band / total_energy,
        "high_band_ratio": high_band / total_energy,
    }


def compute_speech_confidence(voiced_ratio, zero_crossing_rate, spectral_flatness):
    voiced_score = min(max(voiced_ratio / 0.55, 0.0), 1.0)
    zcr_score = 1.0 - min(max(zero_crossing_rate / 0.45, 0.0), 1.0)
    flatness_score = 1.0 - min(max(spectral_flatness / 0.85, 0.0), 1.0)
    return (0.45 * voiced_score) + (0.30 * zcr_score) + (0.25 * flatness_score)


def compute_speech_band_score(spectral_centroid, mid_band_ratio, high_band_ratio):
    centroid_score = 1.0
    if spectral_centroid < 180:
        centroid_score = max(spectral_centroid / 180.0, 0.0)
    elif spectral_centroid > 2600:
        centroid_score = max(1.0 - ((spectral_centroid - 2600) / 2400.0), 0.0)

    mid_score = min(max(mid_band_ratio / 0.45, 0.0), 1.0)
    high_penalty_score = 1.0 - min(max(high_band_ratio / 0.60, 0.0), 1.0)
    return (0.45 * centroid_score) + (0.40 * mid_score) + (0.15 * high_penalty_score)


def compute_webrtc_speech_ratio(samples, sample_rate):
    if samples.size == 0 or sample_rate <= 0:
        return 0.0

    resampled = resample_to_rate(samples, sample_rate, VAD_SAMPLE_RATE)
    pcm16 = np.clip(resampled, -1.0, 1.0)
    pcm16 = (pcm16 * 32767).astype(np.int16)

    frame_size = int(VAD_SAMPLE_RATE * (VAD_FRAME_MS / 1000.0))
    if frame_size <= 0 or pcm16.size < frame_size:
        return 0.0

    total_frames = pcm16.size // frame_size
    if total_frames == 0:
        return 0.0

    vad = webrtcvad.Vad(VAD_MODE)
    speech_frames = 0
    for idx in range(total_frames):
        frame = pcm16[idx * frame_size : (idx + 1) * frame_size]
        if vad.is_speech(frame.tobytes(), VAD_SAMPLE_RATE):
            speech_frames += 1

    return speech_frames / total_frames


def resample_to_rate(samples, source_rate, target_rate):
    if source_rate == target_rate or samples.size == 0:
        return samples.astype(np.float32, copy=False)

    duration = samples.size / float(source_rate)
    target_length = max(1, int(round(duration * target_rate)))
    source_positions = np.linspace(0.0, 1.0, num=samples.size, endpoint=False)
    target_positions = np.linspace(0.0, 1.0, num=target_length, endpoint=False)
    return np.interp(target_positions, source_positions, samples).astype(np.float32)
