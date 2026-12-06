# Engine Build Recipe — Sovereign Azerbaijani STT + TTS

> Ordered plan. Follow steps in sequence. Every AI must give advice that fits the current step only.
> Baseline verified 2026-12-06: code ✅ (6.9k LOC, 22 endpoints), prompts 155, **audio 0**, GPU 0, server 0.

---

## 1. Target (what "as good as Meta/Google/OpenAI" means)

| KPI | Target | Source |
|---|---|---|
| TTS naturalness | MOS ≥ 4.0 / 5 (blind human panel) | gov report §2 |
| TTS speed | RTF < 0.2 on 1 GPU | §2 |
| TTS voices | 1 aggregated male + 1 aggregated female | own product rule |
| STT read speech | WER < 8% | §2 |
| STT phone/spontaneous | WER < 20% | §2 |
| Sovereignty | own weights, no foreign API in production | §1 + sovereignty-position.md |

**Reference models (what "modern" means — we copy the SCIENCE, not the weights):**

| Class | State of the art | Architecture we adopt (published, free) |
|---|---|---|
| TTS | Meta MMS-TTS, Google, OpenAI TTS | **VITS / VITS2** end-to-end (flow + GAN + duration) |
| TTS frontend | all labs | text normalizer + G2P + stress (pure code) |
| STT | Meta MMS-ASR, OpenAI Whisper, Google USM | **Whisper-class encoder-decoder OR Conformer/wav2vec2** |
| Difference vs big labs | they have 1000s of hours + 64 GPUs | we have our own corpus + 1 GPU + focused language = **viable for 1 language** |

## 2. Ingredients check (updated at every stage)

```
code (bot + engine + pipeline) .... ✅
linguistic prompts ................ ✅ 155 → need 500+
clean speech corpus ............... ❌ 0  ← CRITICAL PATH
GPU (sovereign: own card / lab) ... ❌ needed at S3/T2
evaluation panel (5+ natives) .... ❌ classmates count
```

## 3. TTS stages (order is mandatory)

| Stage | Action | Gate to pass before next |
|---|---|---|
| **S0 NOW** | Linguistic frontend: `tts/frontend.py` — text normalizer (numbers, dates, AZN, ə ğ ı ö ü ç ş restore) + extend `nlp/phoneme.py` G2P + stress rules. **Pure code, laptop, 100% ours** | normalizer handles 155 prompts without error |
| **S1 NOW** | Restart collection: recover old voice notes (Telegram export) or re-collect from 0. Expand prompts 155 → 500 covering everyday + numbers + legal + names | 100 approved (≥50 male, ≥50 female) |
| **S2** | Data QC pipeline: silence trim, SNR ≥ 20 dB, transcript verify, dedup — add to `processing_service` | QC passes ≥ 90% of new samples |
| **S3** | **Acquire sovereign GPU** (own card ≈ RTX 3060/4090 class, or offline lab machine). Train **VITS from scratch (Door A)** on own corpus. Target entry: **10–20 h per voice** | model synthesizes intelligible AZ sentences |
| **S4** | Blind MOS panel (5+ native speakers, A/B vs Edge baseline) + round-trip intelligibility | MOS ≥ 4.0 → promote to `final-` engines, Edge removed |

Seed alternative (Door B, ONLY if data < 10 h and time pressure): quarantined `mms-tts-azj` fine-tune — must pass quarantine gate (`sovereignty-position.md` §6). **Door A remains the end goal.**

## 4. STT stages

| Stage | Action | Gate |
|---|---|---|
| **T1 from S1** | Every collected pair = future STT training row. **Auto-transcribe tool** for new data: quarantined Whisper → human verify → store as `text` ground truth (cheap labeling) | transcript verified for ≥ 500 pairs |
| **T2 (after S3 GPU)** | **Whisper-small fine-tune on own pairs** (modern standard for low-resource — same method Google/Meta use at scale). Quarantined weights + own data. Optional later: wav2vec2 self-supervised on ALL unlabeled collected audio (report §9 route) | WER < 20% on own test set (then < 8% read) |
| **T3** | Streaming wrapper + VAD (webrtcvad already installed) + AZ text normalizer inverse (numbers, dates) | live dictation demo works |

## 5. What we explicitly do NOT do

- ❌ Train from random zero on day 1 with <10 h data (waste — model can't learn a language)
- ❌ Use hosted APIs (OpenAI/Google/Azure/Edge) anywhere in production
- ❌ Colab/cloud training (corpus leaves sovereign perimeter)
- ❌ LLM work — that's the government's separate track (report §7), not this repo
- ❌ Fake metrics (stub stays labeled `stub/`)

## 6. Realistic timeline (1 person + helpers, no server)

```
Month 1        S0 + S1 + T1   → collect 100, frontend code, prompts 500
Month 2-3      S2 + GPU buy   → QC pipeline, 500-1000 samples
Month 3-5      S3 TTS train   → first OWN weights (v0) at 10-20h/voice
Month 5-6      S4 MOS + T2    → STT fine-tune, MOS gate, first sovereign release
```

Timeline stretches if collection slows — **data, not code, is the critical path.**

## 7. Definition of done (v1 sovereign release)

1. `mms/whisper/edge` NOT in runtime — engines = own TTS + own STT
2. Both gender voices live in Telegram bot, RTF < 0.2
3. STT endpoint `POST /stt` returns AZ text, WER documented
4. MOS report + WER report filed in `docs/`
5. Model card: weights hash, training data version, consent record (report §13 registry)
