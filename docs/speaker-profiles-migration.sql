CREATE TABLE IF NOT EXISTS speaker_profiles (
    id SERIAL PRIMARY KEY,
    profile_key VARCHAR(100) UNIQUE NOT NULL,
    label VARCHAR(255) NOT NULL,
    gender VARCHAR(20) NOT NULL,
    source_type VARCHAR(50) NOT NULL DEFAULT 'default',
    speaker_id VARCHAR(100),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO speaker_profiles (profile_key, label, gender, source_type, speaker_id)
VALUES
    ('default_female', 'Default Female Voice', 'female', 'default', NULL),
    ('default_male', 'Default Male Voice', 'male', 'default', NULL)
ON CONFLICT (profile_key) DO NOTHING;
