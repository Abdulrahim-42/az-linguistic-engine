# Review Workflow

This guide explains how to review `needs_review` audio samples before they go into training.

## 1. Open Review Queue In pgAdmin

Open:
- `pgAdmin`
- `Servers > PostgreSQL > Databases > az_speech_ml`
- `Query Tool`

Run:

```sql
SELECT
    s.id,
    u.speaker_id,
    u.gender,
    s.prompt_text,
    s.raw_path,
    s.processed_path,
    s.status,
    s.created_at
FROM submissions s
JOIN users u ON u.id = s.user_id
WHERE s.status = 'needs_review'
ORDER BY s.id DESC;
```

## 2. Find The Audio File

Use `processed_path` first.

Example:

```text
C:\Users\ASUS\Desktop\text-to-speech\data\telegram-collector-dataset\processed\user_123456789\male_user_123456789_0004.wav
```

## 3. Listen To The Audio

### Option 1: File Explorer
- copy the `processed_path`
- paste it into Windows Explorer
- double-click the `.wav` file

### Option 2: PowerShell

```powershell
start "" "C:\full\path\to\file.wav"
```

## 4. Decide

If the sample is:
- clear Azerbaijani speech
- the correct prompt
- usable for training

then approve it.

If the sample is:
- animal sound
- random noise
- wrong prompt
- joke or fake recording
- too bad for training

then reject it.

## 5. Approve A Sample

Example for submission `id = 25`:

```sql
UPDATE submissions
SET status = 'approved'
WHERE id = 25;
```

## 6. Reject A Sample

Example for submission `id = 25`:

```sql
UPDATE submissions
SET status = 'rejected'
WHERE id = 25;
```

## 7. Check Approved Samples

```sql
SELECT
    id,
    prompt_text,
    processed_path,
    status,
    created_at
FROM submissions
WHERE status = 'approved'
ORDER BY id DESC;
```

## 8. Training Rule

Only `approved` samples should go into training jobs.
