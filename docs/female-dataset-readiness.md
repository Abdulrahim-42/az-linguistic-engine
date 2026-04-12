# Female Dataset Readiness

## Goal
Prepare the system so that the first approved female speech samples automatically unlock the aggregated `Female Voice` path.

## Current State
- `Female Voice` is visible in the bot.
- There is currently no approved female dataset.
- `get_aggregated_gender_reference_audio("female")` returns `None`.
- Because of that, `Female Voice` currently answers with a clear "not ready yet" message instead of producing broken audio.

## Verified Ready Parts

### 1. Gender Selection In Bot
- File: `apps/telegram-bot/modules/learning.py`
- The learning flow already has:
  - `Kisi -> male`
  - `Qadin -> female`
- This means female contributors can already be registered correctly.

### 2. User Gender Persistence
- File: `apps/telegram-bot/services/db.py`
- `upsert_user_in_db(...)` writes the selected gender into PostgreSQL `users.gender`.
- This is the field later used by aggregated gender queries.

### 3. Submission Persistence
- File: `apps/telegram-bot/services/db.py`
- `insert_submission(...)` stores the submission with the correct user relation.
- Because `users.gender` is already persisted, each approved sample can later be found by gender.

### 4. Review / Approval Pipeline
- File: `apps/ml-engine/services/processing_service.py`
- Female samples go through the same:
  - processing
  - validation
  - review / approval
  flow as male samples.
- No separate code blocker exists for female submissions.

### 5. Aggregated Female Reference Lookup
- File: `apps/ml-engine/services/profile_memory_service.py`
- `get_aggregated_gender_reference_audio("female")` is already implemented.
- As soon as at least one female submission reaches `approved` and has a valid `processed_path`, the lookup can return a real reference audio path.

## What Is Missing
- Approved female voice samples.

## What Happens After The First Approved Female Sample
1. A female user selects `Qadin`.
2. The user sends voice.
3. The sample is processed and approved.
4. `users.gender = female` and `submissions.status = approved` are already enough for the aggregated lookup to find the female processed audio.
5. `Female Voice` can then begin using XTTS with aggregated female reference audio.

## Practical Next Step
- Collect the first approved female samples.
- After that, retest:
  - bot `Female Voice`
  - direct XTTS synthesis with `profile_key=default_female`
