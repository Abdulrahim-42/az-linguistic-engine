-- Base schema for a fresh local database.
-- This file was reconstructed from the SQL issued by the application
-- (apps/telegram-bot/services/db.py and apps/ml-engine/services/*.py).
-- It only contains the three tables that the repo's migration files assume
-- already exist. Everything else is created by the migration files in docs/.

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    telegram_user_id BIGINT NOT NULL UNIQUE,
    speaker_id VARCHAR(100),
    username VARCHAR(255),
    first_name VARCHAR(255),
    gender VARCHAR(20),
    is_blocked BOOLEAN NOT NULL DEFAULT FALSE,
    blocked_reason TEXT,
    blocked_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_users_speaker_id ON users(speaker_id);

CREATE TABLE IF NOT EXISTS prompts (
    id SERIAL PRIMARY KEY,
    prompt_text TEXT NOT NULL UNIQUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS submissions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    prompt_id INTEGER REFERENCES prompts(id) ON DELETE SET NULL,
    prompt_text TEXT,
    storage_backend VARCHAR(50) DEFAULT 'local',
    storage_root TEXT,
    raw_path TEXT,
    processed_path TEXT,
    audio_url TEXT,
    status VARCHAR(50) NOT NULL DEFAULT 'collected',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_submissions_user_id ON submissions(user_id);
CREATE INDEX IF NOT EXISTS idx_submissions_status ON submissions(status);
