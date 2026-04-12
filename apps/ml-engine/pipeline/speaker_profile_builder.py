def build_speaker_profiles(feature_rows: list[dict]):
    speakers = {}

    for row in feature_rows:
        speaker_id = row.get("speaker_id") or "unknown_speaker"
        speaker = speakers.setdefault(
            speaker_id,
            {
                "speaker_id": speaker_id,
                "telegram_user_id": row.get("telegram_user_id"),
                "gender": row.get("gender"),
                "sample_count": 0,
                "total_duration_seconds": 0.0,
                "avg_rms_amplitude": 0.0,
                "avg_peak_amplitude": 0.0,
                "avg_token_count": 0.0,
                "avg_phoneme_count": 0.0,
                "avg_syllable_count": 0.0,
                "avg_suffix_count": 0.0,
            },
        )
        speaker["sample_count"] += 1
        speaker["total_duration_seconds"] += row.get("duration_seconds", 0.0)
        speaker["avg_rms_amplitude"] += row.get("rms_amplitude", 0.0)
        speaker["avg_peak_amplitude"] += row.get("peak_amplitude", 0.0)
        speaker["avg_token_count"] += row.get("token_count", 0.0)
        speaker["avg_phoneme_count"] += row.get("phoneme_count", 0.0)
        speaker["avg_syllable_count"] += row.get("syllable_count", 0.0)
        speaker["avg_suffix_count"] += row.get("suffix_count", 0.0)

    for speaker in speakers.values():
        count = max(speaker["sample_count"], 1)
        speaker["avg_duration_seconds"] = round(speaker["total_duration_seconds"] / count, 3)
        speaker["avg_rms_amplitude"] = round(speaker["avg_rms_amplitude"] / count, 6)
        speaker["avg_peak_amplitude"] = round(speaker["avg_peak_amplitude"] / count, 6)
        speaker["avg_token_count"] = round(speaker["avg_token_count"] / count, 2)
        speaker["avg_phoneme_count"] = round(speaker["avg_phoneme_count"] / count, 2)
        speaker["avg_syllable_count"] = round(speaker["avg_syllable_count"] / count, 2)
        speaker["avg_suffix_count"] = round(speaker["avg_suffix_count"] / count, 2)
        speaker["total_duration_seconds"] = round(speaker["total_duration_seconds"], 3)

    return list(speakers.values())

