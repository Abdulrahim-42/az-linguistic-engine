# Storage Setup

## Current Practice
- audio files are stored in a filesystem storage location
- PostgreSQL stores metadata only
- the collector reads the storage root from `.env`

## Current Environment Variables
- `STORAGE_BACKEND=local`
- `DATA_STORAGE_PATH=...`

## Why This Is Good
- development can continue on the local machine
- later migration to the university server only needs a storage path change
- bot logic and database schema do not need to be redesigned for that move

## Future University Server Move
When the university server is ready:

1. create a folder for the dataset on that server
2. mount it or expose it to the bot machine
3. update only:
   - `DATA_STORAGE_PATH`
4. restart the bot

## Architecture
- audio files: storage path
- metadata: PostgreSQL
- learning pipeline: reads audio from storage path and metadata from database
