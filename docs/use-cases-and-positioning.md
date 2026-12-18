# Use Cases & Market Positioning — AzLingo 1.0

> Strategic companion to `engine-build-recipe.md` (the build plan) and `sovereignty-position.md` (the ownership stance).
> Scope: **every category the engine will serve**, and **which build stage unlocks each one**.
> Rule: mark unshipped items as `⬜ planned` — never present them as done.

---

## 1. Why AzLingo (the moat)

| Pillar | What it means | vs. foreign speech APIs |
|---|---|---|
| **Sovereignty** | Our own fine-tuned weights | No Microsoft / Meta / Google weights or licenses |
| **Data residency** | Audio + text stay in-country | Nothing leaves Azerbaijan |
| **No cutoff risk** | Fully self-hosted | No block / sanction / price-hike risk |
| **AZ-first** | Built for a low-resource language | Big tech treats Azerbaijani as an afterthought |
| **Security** | **VoiceGuard** anti-fraud layer | Voice anti-fraud is rare inside a speech stack |

**One-line pitch:** *"The sovereign speech engine for Azerbaijan — your language, your servers, your rules."*

---

## 2. Capability layers (what the engine provides)

| Layer | Status | What it enables |
|---|---|---|
| **TTS** (sovereign voices) | 🔶 Edge-TTS now → own VITS from scratch | Everything that *speaks* |
| **STT** (AZ Whisper) | ✅ live (`POST /stt`) | Everything that *listens / transcribes* |
| **VoiceGuard** (anti-fraud) | ⬜ planned | Security products (banks, call ops) |
| **On-prem / air-gap deploy** | ⬜ planned | Government & defense |

All categories below are served by **one or more** of these layers.

---

## 3. All use-case categories

| # | Category | Concrete use cases | Engine(s) | Stage |
|---|---|---|---|---|
| 1 | **Government & public services** | e-gov voice assistants (ASAN/mygov), hotline automation, metro/airport/hospital announcements, official archive-to-audio | TTS + STT | S2–S4 |
| 2 | **Media, publishing & culture** | audiobooks, news-site read-aloud, podcast transcription, dubbing, digitizing classic AZ literature | TTS + STT | **S2 (now)** |
| 3 | **Accessibility** | screen-reader for the blind, read-aloud for dyslexia, elderly reading official docs | TTS | S3 |
| 4 | **Business & contact centers** | phone IVR in AZ, bank/telecom voice agents, meeting & call transcription | TTS + STT | S3–S4 |
| 5 | **Security & anti-fraud** | detect cloned/forged voices in banking & call ops (**VoiceGuard**) | Security | ⬜ post-1.0 |
| 6 | **Education** | e-learning narration, language-learning pronunciation, TTS textbooks | TTS + STT | S3 |
| 7 | **Health** | read medical info aloud, transcribe consultations (on-prem, private) | TTS + STT | S3+ |
| 8 | **Defense & national security** | fully on-premise / air-gapped speech, no foreign cloud | TTS + STT | ⬜ post-1.0 |
| 9 | **Diaspora & Turkic expansion** | AZ diaspora services, then Turkish / Kazakh (Turkic family) | TTS + STT | ⬜ post-1.0 |

---

## 4. Build stages → categories unlocked

| Stage | What ships | Unlocks |
|---|---|---|
| **S0** ✅ | AZ text frontend (numbers, AZN, dates, ordinals) | Correct speech for *all* categories |
| **S1** ✅ | 24/7 collection + Telegram storage + human verification | The dataset that feeds every category |
| **S2** 🔶 | Scale verified corpus → **own VITS voice(s)** + STT pairs | **#2 Media/audiobooks**, #1 announcements (v1) |
| **S3** ✅/🔶 | Trained Whisper STT + VITS TTS live (`POST /stt`, `POST /tts`) | #3 Accessibility, #4 Contact centers, #6 Education |
| **S4** 🔶 | Docker stack (PyTorch + Prometheus + Grafana); cloud server pending | #1 Government, #4 Business (production deploy) |
| **post-1.0** ⬜ | VoiceGuard anti-fraud; on-prem/air-gap packaging | #5 Security, #7 Health, #8 Defense, #9 Diaspora/Turkic |

---

## 5. Recommended rollout order

| Phase | Focus | Why first |
|---|---|---|
| **Phase 1 (now)** | **Audiobooks (#2)** + **Government announcements (#1)** | We already have real data (Rasim Balayev, 25 h) → demonstrable |
| **Phase 2** | Contact centers (#4) + Education (#6) + Accessibility (#3) | STT + TTS are live → natural commercial entry |
| **Phase 3** | **VoiceGuard (#5)** + Health (#7) | The security wedge + high-compliance verticals |
| **Phase 4** | Defense (#8) + Diaspora/Turkic (#9) | Needs on-prem packaging + multi-language expansion |

---

## 6. Pitch trio (for high-level arenas)

Lead with the three strongest stories — **culture + sovereignty + security**:

1. **Audiobooks** — proof the engine works (real 25 h single-narrator corpus).
2. **Government sovereignty** — data never leaves AZ; no foreign API.
3. **VoiceGuard** — the novel security angle judges remember.

---

## 7. Non-negotiables (kept from the build plan)

- ✅ Sovereign: own weights, no foreign speech API in production.
- ✅ Data residency: audio/text stay in-country.
- ✅ Real training only — never fake metrics.
- ⚠️ Voice rights: building/testing a voice ≠ permission to **sell** that voice (e.g. Rasim Balayev needs consent for commercial cloning).
