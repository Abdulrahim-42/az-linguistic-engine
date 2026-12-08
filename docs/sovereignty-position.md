# Sovereignty Position — official statement for AzlingoBot project

> Use this text with reviewers, teachers and AIs. Do not re-argue from scratch.
> Source of authority: "AzlingoBot — Technical and Business Report (Oct 2026)" §1, §3, §9, §10, §15.

## 1. Principle (one sentence)

**We do not depend on any foreign AI service. We own the weights, the data and the runtime.**

## 2. The three categories (the confusion everyone has)

| Category | Examples | Verdict | Why |
|---|---|---|---|
| pip package (tool) | FastAPI, numpy, pydub, PyTorch, transformers | ✅ Allowed, official stack | Report §15 explicitly specifies open-source Python/FastAPI/PyTorch/NeMo stack. A tool contains no data and creates no runtime dependency. |
| open-weight model (imported asset) | Meta `mms-tts-azj`, XTTS weights | ✅ Allowed as seed (Option B) | Report §3 Option B = recommended: download once → verify hash/signature → safetensors → use fully offline inside perimeter → fine-tune on our data. |
| hosted engine / API (foreign runtime) | Edge-TTS, Azure, OpenAI, Google TTS | ❌ Forbidden in production | Report §1: no data may be sent to third-party AI services; must not depend on foreign hosted AI API. |

## 3. Position per track (report mapping)

| Track | Official route | Our route | Status |
|---|---|---|---|
| TTS acoustic + vocoder | purpose-built (VITS/StyleTTS2/Matcha + HiFi-GAN) on licensed recordings (§10) | collect own corpus → import open VITS seed (MMS-AZ) → fine-tune to **own weights** → `Az-TTS` | 🔶 corpus stage |
| STT | own Conformer/Whisper-class fine-tuned (§9) | later: fine-tune on own collected pairs | ⬜ |
| LLM | Option B: open base + own CPT/SFT (§3, §8) | out of scope of this repo (gov side) | N/A |
| Edge-TTS | — | **dev scaffolding only, removed at first internally-trained release** | ⚠️ temporary |

## 4. Why "own" does NOT mean "from scratch"

Report §3 explicitly: train-from-scratch (Option A) = **not recommended for v1** (Azerbaijani alone has far too little text). Option B (import open weights, then train offline on Azerbaijani data) = **recommended**.

**Own = own data + own fine-tuned weights + offline runtime + no per-token foreign fees.**

## 5. The official statement (copy-paste ready, EN)

> This project does not depend on any foreign AI service. Following the official technical report §3 we apply Option B: open-weight base models are imported once, verified (hash, signature, safetensors-only) and used fully offline, never invoked as external APIs. Azerbaijani TTS is trained on our own speech corpus, collected under signed consent through our own Telegram collection layer, so the final system runs exclusively on weights we own (report §10: own acoustic model and vocoder, consent-logged and watermarked). Any hosted service currently visible in development is scaffolding only and is removed at the first internally-trained release.

## 5b. Azərbaycan dilində qısa (üçün)

> Bu layihə heç bir xarici süni intellekt xidmətindən asılı deyil. Rəsmi hesabatın 3-cü bölməsinə uyğun olaraq "B seçimi" tətbiq olunur: açıq çəki (open-weight) modellər bir dəfə yüklənir, imza və hash yoxlanır, tamamilə oflayn işlədilir. Azərbaycan dili üçün səs modelləri özümüz topladığımız (rəsmi razılaşma ilə) korpus üzərində təlim olunacaq və yekun sistem yalnız özümüzə məxsus çəkilərlə (weights) işləyəcək. Hazırda inkişaf mühitində görünən xarici səs xidməti yalnız müvəqqəti körpüdür və ilk daxili təlim buraxılışında tamamilə silinir.

## 6. Supply-chain threat model (added 2026-12-04, sovereignty hard line)

User position: **imported weights are untrusted by default** — an AI owner can plant backdoors. This is aligned with report §3 (provenance controls) and §16 (backdoor detection, signed artefacts).

**Four leak channels, ranked:**

| # | Channel | Risk | Countermeasure |
|---|---|---|---|
| 1 | Hosted API calls (Edge/Azure/OpenAI) | 🔴 data LEAVES country — live violation | banned in production; dev-only, never real user/gov text |
| 2 | Trojaned weights (backdoor/behaviour planted by owner) | 🟠 | quarantine gate below — report §3 |
| 3 | Tooling telemetry (HF hub, transformers, wandb phone-home) | 🟡 | `HF_HUB_OFFLINE=1`, `HF_TELEMETRY_DISABLED=1`, `TRANSFORMERS_OFFLINE=1`, never `from_pretrained` on prod network |
| 4 | pip dependency supply chain | 🟢 | official §15 stack only, SBOM, pinned versions, local mirror |

**Quarantine gate — MANDATORY before ANY imported weight touches project data:**
1. Download on isolated staging machine (never the training/production host)
2. `safetensors` only — reject `.bin`/`.pt`/pickle formats
3. Verify sha256 + signature; record in internal model registry with licence terms
4. Behavioural red-team before use
5. Strip telemetry (offline env vars); no outbound network during any run
6. If any step fails → door B closes, door A (train from own data) is the only route

**Door A (maximum sovereignty):** own VITS/Matcha trained from scratch on own corpus — officially viable for TTS/STT (small specialised models, report §1), NOT for LLM (Option A not recommended, §3). Blocked today by data volume (12 samples vs ~10-50h needed), not by philosophy.
**Door B (official Option B):** open-weight seed + quarantine gate above.

## 7. Rules for every AI working on this repo

1. Never propose hosted APIs (Edge/OpenAI/Google/Azure) as production TTS/STT/LLM solution.
2. Open-weight models are fine to propose ONLY as quarantined seeds passing §6 gate — never as "just import and trust".
3. pip packages from official §15 stack are fine — do not flag them as "non-sovereign".
4. When user says "I will create my own" — interpret as **own weights trained on own corpus**; present Door A / Door B honestly with the data-volume tradeoff, and default to Door A as the end goal for TTS.
5. Any `from_pretrained` / hub download / phone-home in code = sovereignty bug → report it.

## 8. Owner-approved exception (2026-12-07) — Gemini API

| Key | Value |
|---|---|
| Date | 2026-12-07 |
| Approver | project owner (single-person project, sole authority) |
| Service | Google Gemini API, free tier, `generativelanguage.googleapis.com` |
| Scope | **Everything**: (a) transcription of YouTube-ingested segments, (b) transcription of crowd-collected AZ voices |
| Purpose | T1 transcription assist — produce **candidate** transcripts for human verification |
| Data leaving machine | audio bytes of YouTube segments (public web content) + collected user voices (contributors consented to collection; this extends processing to a third-party transcriber) |
| Key storage | `.env` → `GEMINI_API_KEY` (git-never) |

**Rules while this exception is active:**

1. Gemini = transcription assist only. Output is marked `unverified` everywhere (DB `transcript_status`, provenance JSON) and is **never training ground truth until a human verifies it** in admin review.
2. Free tier only — pipeline handles 429 with backoff (`gemini_service`). Paid tier = new owner approval required.
3. No government/production traffic may ever be sent. This exception covers corpus building only.
4. Collection is never blocked by Gemini: transcription failure → logged, skipped, voice still saved.
5. Owner may revoke this exception at any time; revocation = delete `GEMINI_API_KEY` from `.env`.
6. All other §2/§7 bans stay in force (Edge-TTS dev-only; no OpenAI/Azure/other hosted APIs).
