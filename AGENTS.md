# AGENTS.md — az-linguistic-engine (canonical project context)

> **Token rule:** Read this file FIRST. Do not re-explore the repo unless a fact here is stale.
> **Freshness:** Update §Status + §Changelog after every structural change. Max 5 changelog lines.
> **Style:** Facts, tables, paths. No prose history. Stale facts must be marked `[?]`.

---

## 1. Identity

| Key | Value |
|---|---|
| Repo | `az-linguistic-engine` (local: `~/az-linguistic-engine`, branch `main`) |
| Goal | **AzLingo 1.0** — Azerbaijani STT + TTS startup engine (24/7 bot collection + Telegram storage + Colab GPU training) |
| Track | Independent Azerbaijani speech startup (open code & shareable `.md` docs; only `.env` secrets stay private) |
| Role of this repo | End-to-end collection layer, Polars Parquet exporter, FastAPI TTS/STT runtime, and Colab GPU training pipeline |
| Owner | Entrepreneur + AI/ML Architect (`main` branch). 24/7 collection runs on Oracle VM (`myserver`); PyTorch GPU training runs on Google Colab |
| Language | Python 3.12 (`requirements-lite.txt` on server; `requirements-train.txt` / Colab GPU for PyTorch training) |
| Status | Live on Oracle VM (`az-ml-engine`, `az-telegram-bot`, `az-backup.timer`). Fake stub removed; Colab Whisper+VITS training ready |

## 2. Repo map

```
AGENTS.md            ← this file (context)
.env                 ← secrets. NEVER commit. Template = .env.example (safe)
README.md            ← product doc (has broken c:\ links, keep in mind)
ml-engine.log        ← runtime log (git-ignored; contained bot token → ROTATED?)
telegram-bot.log     ← runtime log (same)
apps/
  ml-engine/         ← FastAPI :5001, venv .venv312 (py3.12)
    api/server.py    ← all endpoints, 1 file, pydantic models
    tts/synthesize.py← ENGINE ROUTER: XTTS→Edge fallback chain
    nlp/             ← phoneme.py (AZ G2P, IPA) + syllable/morphology/lemma/tokenizer = STUBS ~250 LOC
    pipeline/        ← orchestrator + dataset_loader + feature_builder + speaker_profile_builder
    services/        ← `training` (readiness/manifests/prep), `processing`, `corpus_analytics` (Polars), `metrics` (Prometheus), `stt_service`, `tg_storage_service`, `gemini_service`, `youtube_pipeline_service`, `final_engine`, `profile_memory`, `dataset_consistency`, `analyzer`, `config`
    training/        ← `train_stt.py` (Whisper/Wav2Vec2), `train_tts.py`, `quarantine.py` (optional offline flags)
    data/tts-home/   ← TTS_HOME model cache
    requirements-lite.txt      ← active py3.12 deps
    requirements-xtts-runtime.txt ← legacy py3.11+XTTS, do not install on 3.12
  telegram-bot/      ← python-telegram-bot, venv .venv312
    app.py           ← dispatcher, modes: language→main→learning|tts|admin
    modules/         ← learning.py (collect), tts.py (calls /tts), admin_access|panel|review.py
    services/        ← config, db(psycopg), i18n(az/en), ml_engine(http client), storage, admin_auth
data/telegram-collector-dataset/
  raw/ processed/    ← audio (git-ignored)   metadata/ (git-ignored, fallback)
  prompts/sentences.txt ← TRAKED: AZ sentences users read
docs/                ← 22 files: architecture.md, status-roadmap.md, dataset-schema.md,
                       server-*.md (obsolete-ish: no server now), *.sql migrations
run/RUN.md           ← how to run locally / systemd notes
run/colab_train_azlingo.ipynb ← Google Colab GPU notebook (Whisper STT + VITS TTS fine-tuning)
run/backup.sh        ← 3-2-1 backup: Postgres dump + docs → Telegram channel `-1005832912899` (+sha256)
apps/ml-engine/tools/youtube_ingest.py ← 2nd ingest door: URL/local → split → records.csv + provenance (report §7 gateway)
apps/ml-engine/tools/import_transcripts.py ← deliver Colab/Kaggle Whisper CSV text → provenance (status `unverified_whisper`)
artifacts/           ← generated: manifests, trainer state, final-engines (git-ignored)
```

## 3. Runtime topology

```
Telegram user ⇄ telegram-bot (polling) ──POST 127.0.0.1:5001/tts──▶ ml-engine (FastAPI)
                       │                                                │
                       ├─▶ PostgreSQL 127.0.0.1:5432 az_speech_ml       ├─▶ TTS engine chain (see §5)
                       │   [metadata only, NEVER audio]                │
                       └─▶ data/.../raw + processed (files)            └─▶ artifacts/*.json
```

| Service | Start | Check |
|---|---|---|
| ml-engine | `cd apps/ml-engine && ./.venv312/bin/python -m uvicorn api.server:app --host 127.0.0.1 --port 5001` | http://127.0.0.1:5001/docs |
| telegram-bot | `cd apps/telegram-bot && ./.venv312/bin/python app.py` | log shows `Unified Telegram bot skeleton is running` |
| ffmpeg | `~/.local/bin/ffmpeg` 7.0.2 static | `ffmpeg -version` — REQUIRED by pydub/Edge |

## 4. Data flows

**Learning (collect):** bot shows AZ prompt → user voice msg → `processing_service` normalizes → `raw/`+`processed/` → admin approves in Telegram → DB `submissions(status=approved)` → readiness counts.

**TTS:** bot text → `POST /tts {text,voice,profile_key}` → `resolve_profile_voice()` looks for final-engine/aggregated refs → chain:
1. `xtts` — **DEAD on py3.12** (needs `TTS==0.22.0`, py≤3.11). Uses `language="tr"` hack (AZ unsupported)
2. `edge-tts-az` — **WORKS.** `az-AZ-BabekNeural` (male) / `az-AZ-BanuNeural` (female), needs ffmpeg+internet

## 5. Canonical vocabulary (use these exact terms)

| Term | Meaning |
|---|---|
| `profile_key` | `default_male` / `default_female` (product target = 1 aggregated voice per gender) |
| engines | `edge-tts-az`, `xtts`, `final-male-xtts` — planned: `mms-az-vits` (facebook/mms-tts-azj) |
| `approved` | submission passed admin review = training-eligible |
| readiness | `GET /training/readiness` → counts vs thresholds (20 total / 10 male / 10 female) |
| **stub (removed)** | Fake `synthesis_trainer_service.py` / `Training Job Yarat` deleted 2026-12-09; replaced by `Colab Dataset Export` → Polars Parquet |
| manifests | `artifacts/training-manifests/male_final_*.json` etc. = dataset snapshots |
| DB tables | `users, prompts, submissions, speaker_profiles, training_jobs` (+admin) |
| migrations order | `docs/local-base-schema.sql` → db-storage → speaker-profiles → admin-auth → admin-roles → processing-training-jobs → seed-prompts |
| per-user profiles | INTERNAL training signals, not product output. Product = male/female aggregated only |

## 6. Current truth `[?] = verify before trusting`

| Area | State | Detail |
|---|---|---|
| Edge-TTS | ✅ works | after ffmpeg 7.0.2 installed 2026-10 |
| ML venv | ⚠️ laptop / ✅ VM | laptop venv: transformers but **NO torch**. VM engine venv: **torch 2.16.0+cpu + transformers 4.46.3** (installed 2026-12-19, owner-approved per rule #2) → MMS still unusable (no GPU) |
| Bot venv | ✅ | clean (stray transformers/soundfile removed) |
| PostgreSQL | ✅ installed | psql 16.15 local; `az_speech_ml` + 7 migrations applied 2026-12-07 (user `az_speech`, pw `CHANGE_ME`) `[?]` |
| XTTS | ❌ dead on local py3.12 | university-server deploy (Mar 2026) still runs py3.11+XTTS → **stale, conflicts with local bot** `[?]` |
| Dataset | reset (owner purge) | YouTube corpus (fresh `corpus_stats()` 2026-12-15): **2 videos**, **4** `verified_machine` (~49 s, all machine-only → `verified_human=0`), 0 male / 4 female, `no_text=1757`, 1 `unlabeled_videos`. Remaining: `3YXX11igaOw` (female, `stt_only`) + `5Pa7JqbKMcI` (`stt_only`, 1755 segs, gender unset). `vANQi5Qi99Y` (noisy female TTS) + all other low-quality videos owner bulk-deleted → audio purged from VM (430M, only `5Pa7JqbKMcI`) / laptop (1.5M, no YT audio) / backups (only `3YXX11igaOw`); channel `-1005832912899` clips remain (no `storage_message_id`). Bot: `Videolar & Səslər` + `✓ Videonu Toplu Təsdiqlə` + `🗑 Video Sil` + `🗑 Flaglı Səsləri Sil` + `🔍 QC Nümunə Yoxla` (`artifacts/qc-spotchecks/`) |
| STT | ✅ live (systemd, dev model) | `POST /stt` + `POST /youtube/stt-check` → `local-whisper-az`. Active = `artifacts/models/stt-base` (`openai/whisper-base`, 281 MB, dev scaffolding like Edge) via `STT_MODEL_DIR` systemd drop-in → ~15 s/clip on VM. Trained `artifacts/models/stt` (926 MB, Colab T4) = **too big for 1 GB VM (RTF≈189 → 5-10 min/clip, swap-thrash, Dec-9 OOM history)** → archived for GPU hardware; delete drop-in `/etc/systemd/system/az-ml-engine.service.d/stt-model.conf` to switch back. **No Docker on VM** (old `local-whisper-az` container row = stale) |
| YouTube ingest | ✅ fixed (no proxy) | VM datacenter IP needed a signed-in session + JS runtime. Installed **deno** `~/.deno/bin/deno` + **curl_cffi** on VM; `youtube_cookies.txt` (git-ignored) exported from owner Chrome; `_ytdlp_base_opts()` now adds impersonation + `YOUTUBE_COOKIES_FROM_BROWSER`. Cookies expire → re-export |
| TTS | ⚠️ female Kaggle model DELETED 2026-12-15 → Edge fallback | `artifacts/models/tts-female/` (Kaggle T4×2 VITS, trained on the now-deleted noisy `vANQi5Qi99Y` female set) judged unusable and deleted; Colab backup kept at `artifacts/models/tts-female.bak-colab-20261214`. `default_female` now = Edge-TTS `az-AZ-BanuNeural` until retrained on clean data; `default_male` = Edge-TTS `az-AZ-BabekNeural` |
| Runtime | ✅ Oracle VM + Docker stack | Oracle `myserver` runs 24/7 collection (`deploy-oracle.sh` protects `data/`); local `docker-compose.yml` runs PyTorch `ml-engine` (`:5001`) + `postgres` + `prometheus` (`:9090`) + `grafana` (`:3000`) |
| Trainer | ✅ real Colab + local scripts | Fake `synthesis_trainer_service` stub deleted; admin bot `Colab Dataset Export` exports Polars Parquet for `run/colab_train_azlingo.ipynb` (Whisper STT + `finetune-hf-vits` VITS TTS) |
| Gemini | ✅ fallback chain | key in `.env`. `gemini_service` now uses `model_chain()` + AZ orthography prompt + 503/429 cooldown (`3.6-flash` / `3.5-flash-lite` / `3.7-flash` / `3.1-flash-lite`); all 16 remaining segments transcribed (`unverified_gemini`) |
| Offline ASR | ✅ tool ready (untested on data) | `tools/import_transcripts.py` delivers a Colab/Kaggle `openai/whisper-large-v3` transcript CSV into provenance + records.csv as status `unverified_whisper` (human-verify gate; bot labels it `Whisper`). Use for bulk corpora instead of Gemini. Never overwrites stored text unless `--overwrite` |
| git | ⚠️ manual sync only, no auto-sync | 2 independent clones, one remote `github.com/Abdulrahim-42/az-linguistic-engine.git` (public — anonymous fetch works). **Laptop**: `main` == `origin/main` == `867dba2`, clean; push worked from shell 2026-12-19 (no stored `credential.helper`). **VM** (`/home/ubuntu/az-linguistic-engine`): synced 2026-12-19 to `867dba2` via `git pull --ff-only`, clean, services restarted, no git creds stored. No CI/CD, no webhook, no auto-pull — only `az-backup.timer` runs on VM. Manual `git pull`/`push` only |
| Secrets | 🔴→✅ | old bot token leaked (logs + `origin/python-integration` .env) → **rotated 2026-12-07** `[?]` |
| README | ⚠️ | absolute `c:/Users/ASUS/...` links broken |

## 7. Rules (binding for every AI + human)

1. **Never commit** `.env`, `*.log`, `__pycache__`, `.venv*/`, `artifacts/`, audio. (Source code, modules, and `.md` docs ARE openly shareable.)
2. **Never install** `requirements-xtts-runtime.txt` on py3.12. Never install full ~2 GB PyTorch on the 1 GB Oracle VM or laptop without owner's OK — train on Google Colab GPU.
3. **Architecture & open seeds:** Full position in `docs/sovereignty-position.md` — Edge-TTS is dev scaffolding only; AzLingo 1.0 production uses our own fine-tuned PyTorch weights trained on Google Colab from open seeds (`openai/whisper-small`, `facebook/wav2vec2-xls-r-300m`, `facebook/mms-tts-azj`) + our verified corpus.
4. **Never simulate or fake training metrics.** Always run real PyTorch training & evaluation.
5. Prefer editing existing `services/` over new folders; keep API style = FastAPI + pydantic response models.
6. DB rule: metadata in Postgres, audio stored in Telegram channel `-1005832912899` (pruned locally to save VM disk).
7. Update §6 Status + §10 Changelog here after any structural change.

## 8. AzlingoBot mapping (18 branches → here)

| Branch | Doc target (KPI) | Here | Next |
|---|---|---|---|
| 1 KPIs | MOS ≥4.0, WER <8%, RTF<0.2, fertility<1.8 | ❌ no eval | add eval harness later |
| 2 Sovereignty | no foreign APIs | ⚠️ Edge-TTS | label dev-only |
| 3 AZ challenges | normaliser, G2P, 3 scripts | 🔶 `nlp/phoneme.py` stub | expand + text normaliser (AZN/dates) |
| 4 Architecture | zones/gateway | ❌ | N/A at pilot scale |
| 5 Phases | 5 phases/24mo | 🔶 roadmap.md | map repo→Phase 1-2 |
| 6 Data pipeline | ingest→classify→PII→annotate→version | 🔶 40% (collect+approve+manifest) | add PII (Fin-code) scrub, classification |
| 7 LLM | Az-Base 8B, CPT/SFT | ❌ | out of scope now |
| 8 STT | Conformer/Whisper, WER<8% | ❌ | later: whisper/mms-asr on collected pairs |
| 9 TTS | **VITS/StyleTTS2 + G2P + text norm** | 🔶 Edge only | `mms-tts-azj` = VITS-family = doc-aligned v1 |
| 10 NLP | POS/NER/MT | 🔶 stubs | keep |
| 11 RAG | Qdrant+ACL | ❌ | out of scope |
| 12 MLOps | MLflow/gates | 🔶 JSON artifacts | fine for pilot |
| 13-14 Infra/stack | 64-GPU, k8s | ❌ no server/GPU | gov side |
| 15 Security | zero-trust | 🔴 token-in-log | rotate token, .env.example, hashed admin PIN |
| 16-18 Business/Risk/Gov | — | docs/ habit ✅ | gap-analysis doc |

## 9. Priorities → single source: `docs/engine-build-recipe.md` (S0-S4, T1-T3)

Order: S0 frontend + S1 collect (now) → S2 QC + GPU (month 2) → S3 TTS-from-scratch (month 3-5) → S4 MOS + T2 STT. Baseline: audio=0, prompts=155, GPU=0, server=0 (verified 2026-12-06).

## 10. Changelog (max 5)

- 2026-12-19: **21-video corpus restored to VM + Telegram test buttons + STT runtime**: `run/fetch-corpus.py` pulled **9,737/9,737 clips (1.3 GB)** from TG channel; 21 provenance files path-rewritten (`abdulrahim→ubuntu`) + `records.csv` +7,799 rows. Bot «Videolar & Səslər» got **`▶️ Səs Göndər`** (random kept clip) + **`STT Yoxla`** (clip → local Whisper → text) via new `GET /youtube/videos/{id}/random-clip` + `POST /youtube/stt-check`. Engine venv provisioned with **torch 2.16.0+cpu + transformers 4.46.3** (owner OK, rule #2). Trained 926 MB `artifacts/models/stt` unusable on 1 GB VM (RTF≈189) → active dev model = `openai/whisper-base` (`artifacts/models/stt-base`, 281 MB, ~15 s/clip) behind `STT_MODEL_DIR` systemd drop-in (delete `/etc/systemd/system/az-ml-engine.service.d/stt-model.conf` to revert). Commits `d0ee1a9`+`867dba2`, laptop==origin==VM.
- 2026-12-18: **Offline Whisper transcription path (import tool + gate wiring)**: added `apps/ml-engine/tools/import_transcripts.py` — imports a Colab/Kaggle `openai/whisper-large-v3` transcript CSV (`sample_id=yt:<video_id>:<segment_stem>`, `text`) into `provenance_*.json` + `records.csv`, writing a new **`unverified_whisper`** status (human-verify gate; never overwrites stored text unless `--overwrite`, rule #4). Wired the status into `youtube_pipeline_service.pending_transcripts()` (so it shows in the bot TX queue) and `corpus_stats()` (counts as `unverified`), added it to `apply_qc_results.TOUCHABLE_STATUSES`, and exposed `transcript_status`/`speaker_gender` on `TranscriptItem` so the bot labels the source (`Whisper` vs `Gemini`). Motive: transcribe large channel/audiobook corpora on GPU instead of Gemini.
- 2026-12-15: **Owner bulk-deleted low-quality YouTube videos + purged their audio everywhere**: owner removed many videos via the bot (`🗑 Video Sil`); their audio was then deleted from the VM (only `5Pa7JqbKMcI` kept, dataset **430M**), the laptop (no YouTube audio, **1.5M**) and the backup archives (only `3YXX11igaOw` kept, `sha256` regenerated). Corpus now **2 videos / 4 `verified_machine`** (~49 s, all female, `no_text=1757`). Telegram channel `-1005832912899` clips of those videos could NOT be auto-deleted (pre-`storage_message_id`) → manual only. Also confirmed git: laptop `main`==GitHub `f42234b` clean; VM was **4 commits behind** + 7 modified + 2 untracked, no stored creds, no auto-sync → **synced VM to `f42234b` the same day** (`git clean -fd` + `git reset --hard`, services restarted). Also removed non-data clutter (`_tts_compare_old.wav`, `ml-engine.log`, tracked `az-linguistic-engine-colab.zip`).
- 2026-12-15: **Deleted `vANQi5Qi99Y` (noisy female TTS source) + its Kaggle voice**: owner judged the video's audio unacceptable (noise, low level) and asked to remove it everywhere. Removed: VM provenance (`POST /youtube/videos/delete`), the 3 contaminated `artifacts/training-datasets/az_corpus_*` Parquet exports, laptop `raw/`+`processed/` dirs + 2640 `records.csv` rows + provenance, and the Kaggle `artifacts/models/tts-female/` (kept `tts-female.bak-colab-20261214`); local `ml-engine` container restarted. Corpus dropped **2427→295** `verified_machine` (135 male / 160 female); `default_female` now falls back to Edge-TTS. Caveat: the 2132 channel clips could NOT be purged — ingested before message-id tracking, so no `storage_message_id` exists (only `storage_file_id`).
- 2026-12-14: **YouTube bot-check fixed without a proxy**: VM ingest died with `Sign in to confirm you're not a bot` — the Oracle datacenter IP had no signed-in session and the VM's `node` was v12 (unsupported), so YouTube's n-challenge could not be solved (`PO Token Providers: none`). Fix: installed **deno** 2.9.8 (`~/.deno/bin/deno`) + **curl_cffi** on the VM; exported YouTube cookies from the owner's logged-in Chrome to `youtube_cookies.txt` (git-ignored) at repo root; patched `tools/youtube_ingest.py::_ytdlp_base_opts()` to add browser **impersonation** (`YOUTUBE_IMPERSONATE`, default `chrome`) and a `YOUTUBE_COOKIES_FROM_BROWSER` option (file cookies still supported). End-to-end verified on the VM against the previously failing `UtGSIugMdGM`; `az-ml-engine` restarted. Cookies expire → re-export from the browser periodically.


