# AGENTS.md — az-linguistic-engine (canonical project context)

> **Token rule:** Read this file FIRST. Do not re-explore the repo unless a fact here is stale.
> **Freshness:** Update §Status + §Changelog after every structural change. Max 5 changelog lines.
> **Style:** Facts, tables, paths. No prose history. Stale facts must be marked `[?]`.

---

## 1. Identity

| Key | Value |
|---|---|
| Repo | `az-linguistic-engine` (local: `~/az-linguistic-engine`, branch `main`) |
| Goal | Sovereign Azerbaijani speech system: crowdsourced data collection + TTS via 1 Telegram bot |
| Official target | **AzlingoBot** — gov platform (LLM+NLP+STT+TTS+RAG). Docs: `~/Desktop/AzLingoBot/*.docx` |
| Role of this repo | Seed only: **collection layer (Phase 6) + TTS pilot (§9)**. Not the LLM/RAG/infra part |
| Owner | 1 person, student. No server (school server cancelled), no GPU |
| Language | Python 3.12 (`requirements-lite.txt`). Python 3.11 = legacy only |
| Status | Prototype / pilot. Works: Edge-TTS + collection. Dead: XTTS, STT, real training |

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
    services/        ← 9 services: training(620L) synthesis_trainer(573, STUB) processing(420) final_engine(417) profile_memory(363) dataset_consistency(197) analyzer config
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
run/RUN.md           ← how to run (Linux, py3.12)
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
| **stub** | `synthesis_trainer_service` SIMULATES loss/metrics — never real training. Label `stub/` |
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
| PostgreSQL | ❌ **not installed** | `/training/readiness` = HTTP 500; collection saves broken `[?]` |
| XTTS | ❌ dead | was py3.11-only; user upgraded to 3.12 |
| Dataset | 12 approved male, 0 female `[?]` (as of Oct 2026 docs) |
| STT | ❌ none | only webrtcvad VAD. Whisper/MMS-ASR absent |
| Trainer | stub | fake metrics `loss, speaker_consistency_score…` |
| git | ⚠️ uncommitted | `.gitignore`, `synthesize.py`, `app.py`, `RUN.md`, `requirements-lite.txt`, `local-base-schema.sql` pending `[?]` |
| Secrets | 🔴 | bot token existed in `telegram-bot.log` 60× → **rotate token in @BotFather** |
| README | ⚠️ | absolute `c:/Users/ASUS/...` links broken |

## 7. Rules (binding for every AI + human)

1. **Never commit** `.env`, `*.log`, `__pycache__`, `.venv*/`, `artifacts/`, audio.
2. **Never install** `requirements-xtts-runtime.txt` on py3.12. Never `pip install torch` without user's OK (~2 GB).
3. **Sovereignty = own weights, no foreign APIs.** Full position: `docs/sovereignty-position.md` — pip packages ✅ (official stack), hosted engines ❌ in production (Edge = dev scaffolding on non-sensitive text only), imported open weights = **untrusted by default, quarantine gate §6 mandatory** (isolated download, safetensors-only, hash+red-team, offline env vars) before any project data touches them. End goal for TTS = **Door A: own weights trained on own corpus from scratch** (viable for TTS/STT; not for LLM). "Create my own" = own data + own weights, never "trust foreign weights".
4. **Never present stub metrics as real training results.** Say "stub" explicitly.
5. Prefer editing existing `services/` over new folders; keep API style = FastAPI + pydantic response models.
6. Don't resurrect server/docker plans (no server exists). No containers at this stage.
7. DB rule: metadata in Postgres, audio only on filesystem.
8. Update §Status + §Changelog here after any structural change.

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

## 9. Priorities (refurbishment order)

1. 🔴 Rotate leaked Telegram token; verify `.gitignore` fully applied; commit pending files
2. 🔴 Install/start PostgreSQL OR drop DB-dependent flows temporarily; make `/training/readiness` not 500
3. 🟡 `pip install torch` (CPU) in ml-engine → wire **`facebook/mms-tts-azj`** as `mms-az-vits` engine (doc §9 aligned)
4. 🟡 Engine compare test: Edge vs MMS-az → pick winner (user listens)
5. 🟢 Reach 100 approved (10 male / 10 female threshold), then 1000
6. 🟢 `docs/azlingobot-gap-analysis.md` for the government-facing bridge narrative
7. ⬜ STT seed (whisper-az fine-tune on collected pairs) = contribution to doc Phase 2

## 10. Changelog (max 5)

- 2026-10-13: py3.12 migration complete; ffmpeg 7.0.2; transformers→ml-engine venv; token leak in logs found
- 2026-12-04: created AGENTS.md after AzlingoBot doc review (18-branch gap map)
