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
| ML venv | ⚠️ | transformers 5.19.0 + soundfile installed, **NO torch** → MMS unusable; transformers 5.x ≠ pinned 4.41.2 |
| Bot venv | ✅ | clean (stray transformers/soundfile removed) |
| PostgreSQL | ✅ installed | psql 16.15 local; `az_speech_ml` + 7 migrations applied 2026-12-07 (user `az_speech`, pw `CHANGE_ME`) `[?]` |
| XTTS | ❌ dead on local py3.12 | university-server deploy (Mar 2026) still runs py3.11+XTTS → **stale, conflicts with local bot** `[?]` |
| Dataset | 737 approved (~49.7m) + growing | 7 crowd + 730 verified YT (368M/369F); 11 YT videos stored in TG `-1005832912899` (`az_corpus_20261210_172357` exported via Polars); `Videolar & Səslər` + `✓ Videonu Toplu Təsdiqlə` in bot |
| STT | ✅ live in Docker (`local-whisper-az`) | Trained `artifacts/models/stt/` (`923 MB` Whisper) on Colab T4 GPU; live behind `POST /stt` (`SimpleNamespace` + `WhisperTokenizerFast` for `4.46.3`) |
| TTS | ✅ female live in Docker (`local-vits-az-female`) | Trained `artifacts/models/tts-female/` (`317 MB` `mms-tts-azj-script_latin` VITS) on Colab T4 GPU; `default_male` still Edge-TTS until `tts-male` trained |
| Runtime | ✅ Oracle VM + Docker stack | Oracle `myserver` runs 24/7 collection (`deploy-oracle.sh` protects `data/`); local `docker-compose.yml` runs PyTorch `ml-engine` (`:5001`) + `postgres` + `prometheus` (`:9090`) + `grafana` (`:3000`) |
| Trainer | ✅ real Colab + local scripts | Fake `synthesis_trainer_service` stub deleted; admin bot `Colab Dataset Export` exports Polars Parquet for `run/colab_train_azlingo.ipynb` (Whisper STT + `finetune-hf-vits` VITS TTS) |
| Gemini | ✅ fallback chain | key in `.env`. `gemini_service` now uses `model_chain()` + AZ orthography prompt + 503/429 cooldown (`3.6-flash` / `3.5-flash-lite` / `3.7-flash` / `3.1-flash-lite`); all 16 remaining segments transcribed (`unverified_gemini`) |
| git | ⚠️ uncommitted | `.gitignore`, `synthesize.py`, `app.py`, `RUN.md`, `requirements-lite.txt`, `local-base-schema.sql` pending `[?]` |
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

- 2026-12-11: **AzLingo 1.0 v1 trained on Colab + Docker PyTorch + Prometheus/Grafana live**: trained Whisper STT (`artifacts/models/stt/`) & VITS Female TTS (`artifacts/models/tts-female/`) on Colab T4; wired `stt_service.py` (`WhisperTokenizerFast` + `SimpleNamespace` for `transformers==4.46.3`) & `synthesize.py` (`vocab.json` fallback); built `docker/` + `docker-compose.yml` (`ml-engine` `:5001`, `postgres`, `prometheus` `:9090`, `grafana` `:3000`); verified live round-trip `POST /tts` (`local-vits-az-female`) → `POST /stt` (`local-whisper-az`).
- 2026-12-10: **Pipeline reliability + `Videolar & Səslər` + `System Monitor` + `/dashboard`**: added `monitor_service.py` (`GET /api/monitor`, `GET /dashboard`, bot `System Monitor`); added `Videolar & Səslər` (`GET /youtube/videos`, `POST /youtube/videos/purpose`, `Kişi/Qadın/Naməlum Et`, `TTS+STT/Yalnız STT Et`, `✓ Videonu Toplu Təsdiqlə`); fixed `youtube_ingest.py` (`youtube_cookies.txt`, Deno/Node EJS, streaming 5-min `ffmpeg` OOM fix, `az` subtitle capture), `transcribe_video` race condition, non-blocking bot transcription/auto-gender, `1440m` sliding admin session, `deploy-oracle.sh`.

- 2026-12-09: **Removed fake stub + AzLingo 1.0 Colab GPU workflow**: deleted `synthesis_trainer_service.py`, `synthesis_training_service.py`, `/training/create-job`, `/training/status`, `/synthesis/*` routes, and bot `Training Job Yarat` buttons; replaced with `Colab Dataset Export` (`POST /dataset/export-parquet`); relaxed strict closed-doc/anti-Colab rules in `docs/sovereignty-position.md`, `docs/engine-build-recipe.md`, and `AGENTS.md`; added `run/colab_train_azlingo.ipynb` and `docs/colab-training-guide.md`.
- 2026-12-08: **S0 frontend + Polars + Prometheus + Real PyTorch STT/TTS trainers**: added [frontend.py](apps/ml-engine/tts/frontend.py) (`normalize_az_text`, numbers/AZN/dates/times/ordinals, fixed `nlp/syllable.py` 9 vowels + `nlp/phoneme.py`/`tokenizer.py` `I→ı/İ→i`, passed 155/155 prompts + `POST /normalize`); added `polars` `corpus_analytics_service.py` (`GET /dataset/analytics`, `POST /dataset/export-parquet`); added `prometheus-client`+`psutil` `metrics_service.py` (`GET /metrics` + HTTP/RTF/CPU/RAM/GPU/corpus gauges); added §6 `training/quarantine.py`, `train_stt.py` (Whisper/Wav2Vec2), `train_tts.py` (VITS), `stt_service.py` (`POST /stt`), `local-vits-az` TTS hook, `requirements-train.txt`; fixed `auto_label_gender` 1-vote bug + `QLx_QzzakVY` → `female`.
- 2026-12-08: **Scaled YT ingest + Gemini fallback + 16 tx completed**: added `model_chain()` fallback with 503/429 cooldown + AZ orthography prompt in `gemini_service.py`; transcribed all 16 remaining segments (`DMjxvxGBoL0` 10, `aoIZABmMoBg` 5, `tBgBTnMEPLo` 1 → `unverified_gemini` ready for `Transkript Yoxla`); added playlist/channel/multi-URL batch ingestion (`expand_source_urls`, `ingest_batch`, `POST /youtube/ingest-batch`, bot `STATE_YOUTUBE` multi-link/playlist support, CLI `--sync-telegram/--prune-local/--transcribe`, `run/youtube_sources_clean_az.txt`); ingested clean female audiobook `QLx_QzzakVY` (**102/103** segments kept in TG, pruned locally).
- 2026-12-08: **YT→training + TG sync/prune + QC/edit**: `training_service.py` now merges `verified_human` YT segments (`get_verified_training_samples()`) into manifests/prepared inputs and hydrates missing local audio on-demand from TG `storage_file_id` (cleaning `audio_cache` after job); added shared `tg_storage_service.py` + `run/sync-telegram-storage.py` (rebuilt crowd #1 `.wav`, recovered `DMjxvxGBoL0_0001.wav`, uploaded all 65 missing YT segments + 4 `<49MB` raws, pruned 144 local audio files); upgraded `youtube_ingest.py` `quick_quality_ok` with WebRTC VAD + spectral flatness speech QC + `records.csv` gender sync; added `POST /youtube/transcripts/edit` + bot `✎ Mətni Düzəlt` button.
- 2026-12-08: **Auto-storage pipeline**: YT ingest uploads every kept segment to TG storage channel *during* the split loop (per-segment `storage_file_id`+`sha256` in provenance, incremental writes) — Gemini optional; **splitter fix**: recursive ≤20s slicing (was: cut-once-then-drop → 13-min video lost 93%, now 99.6% kept) + zero-pause audio fallback (pydub returns [] → whole file sliced); re-ingest carries over only on identical sha256 + clears stale records.csv text + **preserves `speaker_gender`** (was: wiped on re-ingest); fixed `fetch-corpus.py` download URL bug (`/file/bot<token>/path`, 404 since day 1) + provenance restore; **+Transkript Yoxla** (human-verify §8): `GET/POST /youtube/transcripts/pending|verify` + admin button, approve→`verified_human` / reject→text erased (re-transcribable); **+auto-gender**: Gemini 2-sample consensus labels `speaker_gender` per video (`/youtube/gender/autolabel|videos/gender|videos/unlabeled`, inconclusive→human asks in TX flow, `Səsi dəyiş` override), YT verified segments now **merge into readiness** (`contrib` crowd/YouTube breakdown, unlabeled-gender fills total only); **job-gate fix**: `get_training_readiness()` now auto-merges YT when called without `yt` (create-job/manifests were crowd-only → refused despite `Bəli`) + restored 7 crowd audios from TG via `run/fetch-corpus.py` (local files were gone → prepare=0 → job never inserted; sub1 has no processed_file_id → 6/7 prepared)
