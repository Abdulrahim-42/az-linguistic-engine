# Current Status And Roadmap

## Current Status

### Structure
- Root structure is clean and stable.
- Active core folders:
  - `apps/telegram-bot`
  - `apps/ml-engine`
  - `data/telegram-collector-dataset`
  - `docs`
  - `run`
- Old `ml-engine/.venv`, `__pycache__`, and generated `artifacts/` were removed during cleanup.

### Data
- Approved submissions exist in PostgreSQL.
- Current approved dataset is male-only.
- Current approved counts:
  - `approved_total = 12`
  - `approved_male = 12`
  - `approved_female = 0`

### Learned Profiles
- `speaker_profiles` table still exists and stores learned/default profiles.
- Current learned profile artifact list is empty because generated artifact state was cleaned.
- Learned profiles can be regenerated from approved dataset.
- Important product decision:
  - learned per-user profiles are not the final product target
  - they are intermediate training signals only
  - final synthesis target should become one aggregated male voice engine and one aggregated female voice engine

### XTTS Runtime
- Main `ml-engine` runtime should use `.venv_xtts`.
- Clean XTTS runtime stack was prepared around:
  - `torch==2.5.1`
  - `torchaudio==2.5.1`
  - `transformers==4.41.2`
  - `TTS==0.22.0`
- XTTS model loading works in the clean runtime when local `TTS_HOME` and shared FFmpeg are available.

### Current TTS State
- `Male Voice` now works in direct `.venv_xtts` runtime test through aggregated male reference audio and XTTS.
- The male path is now stronger than a single-reference bridge:
  - it selects multiple approved male samples
  - it prefers diversity across speakers
  - XTTS is now conditioned with an aggregated male reference set
  - that reference set is now frozen into an aggregated reference manifest
- `Female Voice` is not ready yet because there is still no approved female dataset and no aggregated female reference audio.
- User-facing TTS should now converge to only two final product outputs:
  - `Male Voice`
  - `Female Voice`
- `Male Voice` training path has now reached final-bundle and trainer-run stage:
  - aggregated male training manifest exists
  - prepared male final inputs exist
  - aggregated male synthesis bundle exists
  - male final trainer state exists

## Main Problems To Solve

1. Keep live `ml-engine` runtime stable for aggregated XTTS synthesis.
2. Build and expand approved female dataset.
3. Rebuild only the artifact layers needed for aggregated male/female training.
4. Continue shifting model design fully away from per-user output and toward final aggregated gender voices.
5. Start aggregated training preparation for female voice once approved female data exists.

## Roadmap

### Phase 1: Runtime Recovery
- Stabilize live TTS runtime in `.venv_xtts`.
- Keep `Male Voice` healthy through aggregated XTTS reference path.
- Return clear UX feedback when `Female Voice` is selected before female approved data exists.
- Confirm the server is started only with `.venv_xtts`.

### Phase 2: Aggregated Training Recovery
- Re-run:
  - approved manifest export
  - training input preparation
  - pipeline run
  - synthesis training prepare
  - synthesis trainer run
- Regenerate only the artifact layers needed for aggregated training state.
- Keep per-user learned signals internal only, not user-facing.

### Phase 3: Aggregated Voice Direction
- Define final `male_voice_engine` and `female_voice_engine` targets.
- Use approved speaker data to build aggregated male and female synthesis memory.
- Build stable aggregated reference manifests so live inference uses deterministic approved sample sets.
- Build aggregated gender training manifests so final male/female engine training uses explicit same-gender approved datasets.
- Add dataset consistency audit and recovery so approved training pools never silently point to missing processed audio.
- Build final aggregated synthesis bundles so trainer state starts from gender-specific final-engine inputs.
- Keep per-user learned profiles only for internal validation and training support.

### Phase 4: Female Dataset Expansion
- Collect approved female speech samples.
- Generate first female aggregated training bundle.
- Validate female final-voice training direction.

### Phase 5: Product Hardening
- Standardize one production runtime path.
- Recreate only the needed artifact layers.
- Keep cleanup discipline so generated state and source code stay separate.
- Expose final product voices as:
  - `Male Voice`
  - `Female Voice`
- Reduce direct user-facing dependency on per-user learned profiles.

## Immediate Next Step
- Choose between:
  - expanding female data collection so the first `Female Voice` final path can start
  - or building the next `male final inference bridge` layer on top of the completed male trainer state
