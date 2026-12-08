-- Gemini transcription assist (owner-approved exception: docs/sovereignty-position.md §8).
-- Transcripts are CANDIDATES until a human verifies them (admin review).

ALTER TABLE submissions ADD COLUMN IF NOT EXISTS gemini_transcript TEXT;
ALTER TABLE submissions ADD COLUMN IF NOT EXISTS transcript_status TEXT;
