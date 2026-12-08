-- TEMPORARY storage mode (until university server): audio lives in the private
-- Telegram channel, local disk keeps only paths. file_ids let us download back.
-- Revert: drop these columns and restore local DATA_STORAGE_PATH usage.

ALTER TABLE submissions ADD COLUMN IF NOT EXISTS raw_file_id TEXT;
ALTER TABLE submissions ADD COLUMN IF NOT EXISTS processed_file_id TEXT;
