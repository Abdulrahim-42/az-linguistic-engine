ALTER TABLE submissions
ADD COLUMN IF NOT EXISTS storage_backend VARCHAR(50) DEFAULT 'local';

ALTER TABLE submissions
ADD COLUMN IF NOT EXISTS storage_root TEXT;

UPDATE submissions
SET
    storage_backend = COALESCE(storage_backend, 'local'),
    storage_root = COALESCE(storage_root, raw_path, processed_path)
WHERE storage_backend IS NULL
   OR storage_root IS NULL;
