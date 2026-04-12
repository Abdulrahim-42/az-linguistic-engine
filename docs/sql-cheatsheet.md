# PostgreSQL Cheat Sheet

This file is for daily use in `pgAdmin`.

Open:
- `pgAdmin`
- `Servers > PostgreSQL > Databases > az_speech_ml`
- `Query Tool`

Then run the queries below when needed.

## 1. See All Main Tables

```sql
SELECT * FROM users ORDER BY id DESC;
SELECT * FROM prompts ORDER BY id DESC;
SELECT * FROM submissions ORDER BY id DESC;
SELECT * FROM speaker_profiles ORDER BY id DESC;
```

## 2. See Only User Summary

```sql
SELECT
    id,
    telegram_user_id,
    speaker_id,
    username,
    first_name,
    gender,
    created_at
FROM users
ORDER BY id DESC;
```

## 3. See Only Submission Summary

```sql
SELECT
    id,
    user_id,
    prompt_id,
    prompt_text,
    storage_backend,
    storage_root,
    raw_path,
    processed_path,
    status,
    created_at
FROM submissions
ORDER BY id DESC;
```

## 4. See User With Their Voice Records

```sql
SELECT
    u.id AS user_db_id,
    u.telegram_user_id,
    u.speaker_id,
    u.username,
    u.first_name,
    u.gender,
    s.id AS submission_id,
    s.prompt_text,
    s.raw_path,
    s.processed_path,
    s.status,
    s.created_at
FROM submissions s
JOIN users u ON u.id = s.user_id
ORDER BY s.id DESC;
```

## 5. Find All Voice Records For One Speaker

Replace `user_123456789` with the real speaker id.

```sql
SELECT
    u.speaker_id,
    s.id AS submission_id,
    s.prompt_text,
    s.raw_path,
    s.processed_path,
    s.created_at
FROM submissions s
JOIN users u ON u.id = s.user_id
WHERE u.speaker_id = 'user_123456789'
ORDER BY s.id DESC;
```

## 6. Count How Many Voices Were Collected

```sql
SELECT COUNT(*) AS total_submissions
FROM submissions;
```

## 7. Count How Many Users Joined

```sql
SELECT COUNT(*) AS total_users
FROM users;
```

## 8. Count Voices By Gender

```sql
SELECT
    u.gender,
    COUNT(*) AS total_submissions
FROM submissions s
JOIN users u ON u.id = s.user_id
GROUP BY u.gender
ORDER BY u.gender;
```

## 9. See Speaker Profiles

```sql
SELECT
    id,
    profile_key,
    label,
    gender,
    source_type,
    speaker_id,
    is_active,
    created_at
FROM speaker_profiles
ORDER BY id;
```

## 10. See Active Prompts

```sql
SELECT
    id,
    prompt_text,
    language_code,
    is_active,
    created_at
FROM prompts
WHERE is_active = TRUE
ORDER BY id;
```

## 11. Reset Collection Data

This removes runtime collection data but keeps `speaker_profiles`.

```sql
TRUNCATE TABLE submissions RESTART IDENTITY CASCADE;
TRUNCATE TABLE users RESTART IDENTITY CASCADE;
```

## 12. Check Current Table Columns

```sql
SELECT
    table_name,
    column_name,
    data_type
FROM information_schema.columns
WHERE table_name IN ('users', 'prompts', 'submissions', 'speaker_profiles')
ORDER BY table_name, ordinal_position;
```

## 13. Quick Health Check

```sql
SELECT COUNT(*) AS users_count FROM users;
SELECT COUNT(*) AS submissions_count FROM submissions;
SELECT COUNT(*) AS prompts_count FROM prompts;
SELECT COUNT(*) AS speaker_profiles_count FROM speaker_profiles;
```

## 14. Review Queue

```sql
SELECT
    id,
    user_id,
    prompt_text,
    status,
    created_at
FROM submissions
WHERE status IN ('needs_review', 'rejected', 'approved')
ORDER BY id DESC;
```

## 15. Approved Samples For Training

```sql
SELECT
    id,
    user_id,
    prompt_text,
    processed_path,
    status
FROM submissions
WHERE status = 'approved'
ORDER BY id DESC;
```

## 16. Training Jobs

```sql
SELECT
    id,
    model_name,
    dataset_version,
    status,
    total_samples,
    processed_samples,
    created_at
FROM training_jobs
ORDER BY id DESC;
```

## Notes

- `users` = who sent data
- `submissions` = which voice sample was sent
- `prompts` = which text the user read
- `speaker_profiles` = which TTS profiles exist
- audio files are stored on disk, not inside PostgreSQL
