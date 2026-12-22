# trae.md — session stage log (Kaggle Track B: Azerbaijani VITS female voice)

> **Purpose:** durable hand-off log. If the current Kaggle account gets GPU-limited and we move to a
> **new account / new notebook**, this file is the source of truth for *what we did, in what order, with
> which fixes*. Read this top-to-bottom before resuming work.
> **Companion docs:** `hackathon.md` (overall on-premise bank IVR plan, Track A/B split),
> `run/colab_train_azlingo.ipynb` (reference training notebook).
> **Last updated:** 2026-12-19 (Track B VITS fine-tune in progress).

---

## 1. What Track A vs Track B are

| Track | What | Status |
|---|---|---|
| **A** | Use `facebook/mms-tts-azj-script_latin` directly (zero-shot, no fine-tune) → offline export | ✅ done, `azlingo-ttsA-offline.zip` |
| **B** | Fine-tune MMS VITS on our own **7,799 audiobook-style clips** → a custom female voice | 🔄 in progress (this log) |

Track B output target: `azlingo-ttsB-female.zip` (HF `VitsModel` dir), drop into
`~/az-linguistic-engine/artifacts/models/`.

---

## 2. Kaggle filesystem layout (all under `/kaggle/working/`)

```
/kaggle/working/
├── clips/                          # 7,799 wav clips (from Telegram/audiobook corpus)
├── transcripts.json                # 7,799 {sample_id: text} (Whisper large-v3 output)
├── az_tts_hf_female/               # HF "audiofolder" dataset (per-split metadata.jsonl!)
│   ├── train/                      # 7,642 wav + metadata.jsonl  (file_name,text,speaker_id)
│   ├── test/                       # 155 wav  + metadata.jsonl
├── seeds/
│   └── mms-tts-azj-vits/           # converted VITS seed (config.json + model.safetensors)
├── finetune-hf-vits/               # cloned repo: github.com/ylacombe/finetune-hf-vits (HEAD 6f3f51f)
│   └── utils/plot.py               # PATCHED (matplotlib fix — see §5)
├── vits_train_config.json          # the training config (see §4)
└── azlingo-tts-female-v1/          # OUTPUT dir
    ├── checkpoint-<step>/          # accelerator.save_state, save_total_limit=2
    └── config.json / tokenizer*    # saved model artifacts
```

---

## 3. Stages

### B1 — clips + transcripts  ⚠️ TRANSCRIPTS MUST BE REGENERATED
- 7,799 clips in `/kaggle/working/clips/`, texts in `/kaggle/working/transcripts.json`.
- **The transcripts are NOT stored locally** (verified 2026-12-19): they lived only in the Kaggle
  `transcripts.json` and were wiped with the session. The local `provenance_*.json` segments have **no**
  `text` field, and `records.csv` holds text for only **186 unrelated rows** (videos `5i7I2QjlD98`,
  `QLx_QzzakVY`, `tBgBTnMEPLo`, `DMjxvxGBoL0`, `aoIZABmMoBg`) — **none** of the 7,799 clips.
  ⇒ regenerate them with **`openai/whisper-large-v3`** (audio is 6.04 h total) before B2.
- Corpus **audio** survives in `~/az_clips.zip` (7,799 wav, `processed/youtube/<video_id>/yt_*.wav`).
- Corpus index (Telegram file_ids) came from the **Kaggle dataset `tg_files.csv`**
  (cols `sample_id,file_id`, 7,799 rows; `sample_id` = `yt:<video_id>:<segment>`). NOTE: that dataset is
  **private** — a new Kaggle account cannot mount it unless it is shared/duplicated.

Regenerate transcripts (run once, GPU, then also persist them back via `tools/import_transcripts.py`):
```python
import torch, librosa, csv
from pathlib import Path
from transformers import WhisperForConditionalGeneration, WhisperProcessor
MODEL="openai/whisper-large-v3"; BATCH=16; dev="cuda"; dt=torch.float16
proc=WhisperProcessor.from_pretrained(MODEL)
m=WhisperForConditionalGeneration.from_pretrained(MODEL, torch_dtype=dt).to(dev).eval()
def sid_of(p): return f"yt:{p.parent.name}:{p.stem}"   # processed/youtube/<vid>/yt_<vid>_NNNN.wav
wavs=sorted(Path("/kaggle/working/clips").rglob("*.wav")); out=[]
for i in range(0,len(wavs),BATCH):
    ch=wavs[i:i+BATCH]
    try:
        a=[librosa.load(str(p),sr=16000,mono=True)[0] for p in ch]
        ft=proc(a,sampling_rate=16000,return_tensors="pt").input_features.to(dev,dtype=dt)
        with torch.no_grad(): ids=m.generate(ft, language="az", task="transcribe")
        tx=proc.batch_decode(ids, skip_special_tokens=True)
    except Exception as e:
        print("batch fail",e); tx=[""]*len(ch)
    out += [{"sample_id":sid_of(p),"text":(t or "").strip()} for p,t in zip(ch,tx)]
    if (i//BATCH)%10==0: print(f"{min(i+BATCH,len(wavs))}/{len(wavs)}")
with open("/kaggle/working/transcripts.csv","w",encoding="utf-8",newline="") as f:
    w=csv.DictWriter(f,fieldnames=["sample_id","text"]); w.writeheader(); w.writerows(out)
print("wrote transcripts.csv", len(out))
```

### B2 — build HF `audiofolder` dataset
- `/kaggle/working/az_tts_hf_female/` with `train/` (7,642), `test/` (155). **Each split dir must hold its
  own `metadata.jsonl`** (`{"file_name": "<basename>.wav", "text": "...", "speaker_id": "female"}`).
  Loads as columns `['audio','text','speaker_id']`.
- ⚠️ **Verified 2026-12-20 (empirically, locally with `datasets`):**
  - A single **root `metadata.csv` is silently IGNORED** → the loader treats the split dir names as labels,
    giving `cols=['audio','label']` and a broken `speaker_id`. **Do not use a root metadata file.**
  - **Per-split `metadata.csv`** → `ValueError: file_name or *_file_name must be present as dictionary key`.
  - Split-prefixed `file_name` (e.g. `train/x.wav`) also fails. ⇒ use **per-split `metadata.jsonl`** with
    **basename** `file_name`.
  - `datasets` **5.2.0 and 4.8.5 both raise** `ImportError: To support encoding audio data, please install
    'torchcodec'` when *building* the audiofolder. Pin **`datasets==3.6.0`** (soundfile backend) → decodes at 16000 Hz.
- Split ≈ 98 % train / 2 % test.

### B3 — seed model
- `facebook/mms-tts-azj-script_latin` converted to a VITS **training** seed (adds discriminator) →
  `/kaggle/working/seeds/mms-tts-azj-vits/` (config + safetensors). Single-speaker (`num_speakers: 1`,
  `speaker_embedding_size: 0`, 16000 Hz).

### B4 — training config `/kaggle/working/vits_train_config.json`
Key values:
```
output_dir        = /kaggle/working/azlingo-tts-female-v1
dataset_name      = /kaggle/working/az_tts_hf_female
speaker_id_column_name = "speaker_id"
model_name_or_path     = /kaggle/working/seeds/mms-tts-azj-vits
num_train_epochs  = 20
per_device_train_batch_size = 8
per_device_eval_batch_size  = 8
learning_rate     = 2e-5
fp16              = true
eval_steps        = 500
save_steps        = 500
save_total_limit  = 2
report_to         = "none"
# loss weights: mel=35, disc=3, kl=1.5, duration=1, fmaps=1, gen=1
resume_from_checkpoint = "latest"     # ADDED so restarts continue instead of starting over
```

### B5 — fine-tune
Launch (from `/kaggle/working/finetune-hf-vits/`):
```
python -u run_vits_finetuning.py /kaggle/working/vits_train_config.json
```
- 7,639 train examples, **19,100 total optimization steps**, ~1.15 it/s (1× T4 ≈ 4–4.5 h).
- Only **one** of the two T4s is used because we launch with plain `python`, not `accelerate launch`.
  Accepted — do not restart just for that.
- The `cudart_stub.cc:31] Could not find cuda drivers...` line is an **absl/glog false alarm** — torch is
  really on GPU (log prints `device: cuda:0, n_gpu: 2`). Confirm with `!nvidia-smi`.

### B6 — synthesize + zip (do after B5 reaches 19100/19100)
```python
import torch, soundfile as sf, shutil
from pathlib import Path
from transformers import VitsModel, AutoTokenizer
RUN = Path("/kaggle/working/azlingo-tts-female-v1"); OUT = Path("/kaggle/working/out"); OUT.mkdir(exist_ok=True)
model = VitsModel.from_pretrained(RUN).to("cuda").eval()
tok   = AutoTokenizer.from_pretrained(RUN)
text  = "Salam, bu AzLingo səsli IVR sistemidir. Balansınız on manatdır."
inputs = tok(text, return_tensors="pt").to("cuda")
with torch.no_grad():
    wav = model(**inputs).waveform[0].float().cpu().numpy()
sf.write(OUT / "test.wav", wav, model.config.sampling_rate)
shutil.make_archive("/kaggle/working/azlingo-ttsB-female", "zip", RUN)
```
Then download `azlingo-ttsB-female.zip` from the Kaggle **Output** pane.

---

## 4. Environment pins (Kaggle)

| Package | Pin | Why |
|---|---|---|
| `transformers` | **==4.46.3** | Kaggle shipped v5.20.2; v5 lacks `send_example_telemetry` and breaks `VitsConfig.pad_token_id` |
| `datasets` | **==3.6.0** | 5.2.0 / 4.8.5 raise `ImportError: ... install 'torchcodec'` when building the audiofolder; 3.6.0 uses the soundfile backend |
| `soundfile` / `librosa` | present | audio decode + the `plot.py`/feature path |
| `accelerate` | present | not used via `accelerate launch` (see B5) |

---

## 5. Patches / gotchas (critical — apply on every fresh clone)

### 5a. `KeyError: 'speaker_id'` (upstream bug ylacombe/finetune-hf-vits#35)
Single-speaker MMS needs no `speaker_id`, but the script hard-indexes `batch["speaker_id"]` at 3 model-call
sites (lines 1099, 1288, 1390 on HEAD `6f3f51f`). Use a **literal** replace — a regex-based replace returned
`bad left: 3` (the literal string has no spaces around `=`):

```python
from pathlib import Path
p = Path("/kaggle/working/finetune-hf-vits/run_vits_finetuning.py")
s = p.read_text()
n = s.count('speaker_id=batch["speaker_id"]')
s = s.replace('speaker_id=batch["speaker_id"]', 'speaker_id=batch.get("speaker_id")')
p.write_text(s); compile(s, str(p), "exec")
print("5a call replaced:", n, "| bad left:", s.count('speaker_id=batch["speaker_id"]'),
      "| good:", s.count('speaker_id=batch.get('))
```
Expected: `5a call replaced: 3 | bad left: 0 | good: 3`.
The collator (lines 380–381/750–754) is already single-speaker-safe (only fires when the key exists) → no
extra patch needed there.

### 5b. `AttributeError: 'FigureCanvasAgg' object has no attribute 'tostring_rgb'`
matplotlib ≥3.10 removed `tostring_rgb`. Crashes at **eval** (every `eval_steps`) in `utils/plot.py`
(lines 30 and 59). Whitespace-agnostic (and idempotent) fix:

```python
from pathlib import Path
p = Path("/kaggle/working/finetune-hf-vits/utils/plot.py")
lines = p.read_text().splitlines()
out, i, changed = [], 0, 0
while i < len(lines):
    ln = lines[i]
    if "tostring_rgb()" in ln:
        indent = ln[: len(ln) - len(ln.lstrip())]
        out.append(indent + "data = np.asarray(fig.canvas.buffer_rgba())[:, :, :3]")
        changed += 1
        if i + 1 < len(lines) and "data.reshape(" in lines[i + 1] and "get_width_height" in lines[i + 1]:
            i += 2; continue
        i += 1; continue
    out.append(ln); i += 1
new = "\n".join(out) + "\n"; p.write_text(new)
print("patched:", changed, "| tostring_rgb left:", new.count("tostring_rgb"))
assert new.count("tostring_rgb") == 0
```
Expected: `patched: 2 | tostring_rgb left: 0`.
**Always clear `__pycache__` after patching**, and always apply the patch in the **same cell as the launch**
(a setup cell that re-clones the repo silently reverts it).

### 5c. Resume
- Checkpoints are saved **before** eval (`save_state` at “Saved state to …”), so a crash at eval still has
  a usable checkpoint. `resume_from_checkpoint: "latest"` makes a re-run continue from the newest one.
- Costs at most `save_steps` (500) steps on a restart.

### 5d. `ImportError: cannot import name 'VideoReader' from 'torchvision.io'` (datasets + new torchvision)
**Hit on Kaggle 2026-12-20** (the v1 commit run died here, right after transcription). `datasets==3.6.0`'s
`NumpyFormatter._tensorize` runs `from torchvision.io import VideoReader` for **every** numpy array (no early
return before it), but Kaggle's newer `torchvision` removed `VideoReader` → the first
`vectorized_datasets.map(prepare_dataset)` dies with `preprocess train dataset: 0/7642`. It does **not**
reproduce locally (no `torchvision` installed → `config.TORCHVISION_AVAILABLE` is False). Fix = neutralize
that branch in the installed `datasets` package (the training **subprocess** re-imports it from disk):

```python
import re, shutil, datasets
from pathlib import Path
npf = Path(datasets.__file__).parent / "formatting" / "np_formatter.py"
pat = re.compile(r'\n\s*if config\.TORCHVISION_AVAILABLE and "torchvision" in sys\.modules:\n'
                 r'\s*from torchvision\.io import VideoReader\n\s*\n'
                 r'\s*if isinstance\(value, VideoReader\):\n\s*return value[^\n]*\n')
t2, nd = pat.subn("\n", npf.read_text())
npf.write_text(t2)
assert nd == 1 and "VideoReader" not in t2
for d in Path(datasets.__file__).parent.rglob("__pycache__"):
    shutil.rmtree(d, ignore_errors=True)
print("5d neutered:", nd)
```
Expected: `5d neutered: 1`. The patch edits the on-disk package, so the separate
`python run_vits_finetuning.py` subprocess is also covered.

---

## 6. Long-run / monitoring (Kaggle UI quirks)

- A running cell shows `[*]`. Find the live tqdm bar with **Ctrl+F → `it/s`**.
- You **cannot** run other cells while a foreground cell is training (Jupyter runs one cell at a time).
- To watch progress from any cell, run it **detached** with a log:
```python
import subprocess, time, os
subprocess.run(["bash","-lc",
  "cd /kaggle/working/finetune-hf-vits && setsid nohup python -u "
  "run_vits_finetuning.py /kaggle/working/vits_train_config.json "
  "> /kaggle/working/train.log 2>&1 < /dev/null & echo LAUNCHED"], capture_output=True)
time.sleep(20); print(open("/kaggle/working/train.log").read()[:900] if os.path.exists("/kaggle/working/train.log") else "NO LOG")
```
Monitor:
```python
!pgrep -af run_vits_finetuning.py || echo "NOT RUNNING"
!tail -c 400 /kaggle/working/train.log
!ls -d /kaggle/working/azlingo-tts-female-v1/checkpoint-* 2>/dev/null
```
- `/kaggle/working` survives only as long as the **session**. Closing the browser is fine (server keeps
  running); **ending the session wipes it**. Use **Save Version** periodically — that is the only durable
  snapshot.
- Kaggle GPU quota ~30 h/week per account → when limited, switch account (see §8).

---

## 7. Current status (VERDICT: DONE — Track-B female voice trained, installed, and live)

- **v2 finished `KernelWorkerStatus.COMPLETE` at 14:19 (2026-12-20).** Log tail:
  `training return code: 0` → `TRAIN DONE` → `EXPORT DONE -> /kaggle/working/azlingo-ttsB-female.zip + out/test_female.wav`.
  All stages passed: `5d np_formatter neutered: 1`, `datasets version: 3.6.0`, `audiofolder self-test OK`,
  `reused transcripts -> train: 7643 test: 156`, `clips found: 7799`, `dataset built. missing clips: 0`.
- **Artifacts downloaded** (2026-12-20). `kaggle kernels output` stayed `429`-limited (~1.5 h), so the owner
  downloaded `azlingo-ttsB-female.zip` (2.05 GB) from the notebook **Output** tab in the browser instead.
  The zip holds the final model at root (`model.safetensors` 332 MB, **83,015,478 params F32**, `config.json`
  `architectures: VitsModelForPreTraining`, 16000 Hz, `vocab_size` 42) + two `checkpoint-18500/19000/`
  dirs (optimizer/scheduler state, ~1.5 GB, **not needed**).
- **Installed + verified live.** Extracted only the 7 root model files →
  `artifacts/models/tts-female/` (auto-detected by `synthesize.py::_resolve_local_vits_dir`). The running
  Docker `ml-engine` (`:5001`) container mounts `./artifacts`, so `POST /tts {profile_key:default_female}`
  now returns **`engine: "local-vits-az-female"`** (was `edge-tts-az`). Loaded in 0.2 s, 1.9 s total, AZ
  sentence → 3.7 s WAV (peak 0.31 / rms 0.04 = normal speech). Demo sample:
  `~/Downloads/azlingo-ttsB-female_test.wav`. **Male is unchanged (still Edge-TTS) — this model is female-only.**

- Earlier attempt (v1, notebook `notebookdfb03be641` Version 1) **ERRORED** at the first
  `vectorized_datasets.map(prepare_dataset)` (`preprocess train dataset: 0/7642`) with
  `ImportError: cannot import name 'VideoReader' from 'torchvision.io'` — see **§5d** for the root cause
  + fix. Everything before it succeeded: **7,799 transcripts (68.4 min, 0 blank)**; dataset built
  (7,643 train / 156 test); config parsed.
- **Transcripts were RECOVERED** (no re-transcription needed): the partial v1 output download
  `/tmp/azlingo_out/az_tts_hf_female/{train,test}/metadata.jsonl` holds all 7,799 rows (text). Shipped
  as the tiny Kaggle dataset **`abdulrahimimranoglu/azlingo-tts-female-text`** (`train_metadata.jsonl`
  = 7,643 rows, `test_metadata.jsonl` = 156 rows), mounted by v2 → **re-transcription skipped**.
- **v2 = `notebookdfb03be641` Version 2** (pushed 2026-12-20, generated by `/tmp/build_nb2.py`): same
  notebook + **§5d patch** + cell-4 reuse of the shipped texts + cell-5 pairing of `halodaayi` clips.
  Runs **server-side as a commit run** → laptop may be switched off. Poll with
  `kaggle kernels status abdulrahimimranoglu/notebookdfb03be641`.
- On COMPLETE: fetch `azlingo-ttsB-female.zip` + `out/test_female.wav` with
  `kaggle kernels output abdulrahimimranoglu/notebookdfb03be641 -p /tmp/azlingo_final --file-pattern "azlingo-ttsB-female\.zip|test_female\.wav"`,
  then drop the zip into `~/az-linguistic-engine/artifacts/models/`.
- Earlier session (before v2) **was wiped**: `checkpoint-4000/4500` were **unrecoverable from Kaggle**
  (no saved Version). The same Wipe also lost the first `transcripts.json` — now mitigated by the text
  dataset above.
- Notebooks belong to account **Abdulrahim Imranoglu** (private): `notebookca44a2bc09`,
  `notebookdfb03be641`, `notebookc930ebe9f0`, `notebook02d39fbb76`, `notebook6f7540732d`.

### Durable LOCAL copies (survive the wipe — verified 2026-12-19)

| Path | Size | What |
|---|---|---|
| `~/Downloads/azlingo-tts-female-v1.zip` | 295 M | **A previously trained Track-B female `VitsModel`** (Dec 14): `config.json` (`VitsModelForPreTraining`, `num_speakers:1`, 16000 Hz) + 332 MB `model.safetensors` + tokenizer/vocab. **Loadable as-is** → strongest fallback deliverable. |
| `~/az_clips.zip` | 763 M | Corpus **audio**: `processed/youtube/<video_id>/yt_<video_id>_NNNN.wav`. Enough to rebuild B2 without re-downloading. |
| `~/az-linguistic-engine/data/telegram-collector-dataset/metadata/records.csv` | 3.9 M | Corpus **text** (12,291 rows, `id|speaker_id|gender|text|raw_path|processed_path|audio_url|date`). |
| `~/tg_files.csv.gz` | 294 K | Corpus index (`sample_id,file_id`) for the Telegram storage channel. |

### Recovery options
| Option | What | Trade-off |
|---|---|---|
| **(a) Reuse Dec-14 model** | Test `~/Downloads/azlingo-tts-female-v1.zip` by loading + synthesizing; if acceptable → ship as Track B. | Fast; but it is a ~Dec-14 snapshot (fewer steps than 4,500) and not re-verified end-to-end. |
| **(b) Rebuild + retrain** | New Kaggle session: rebuild B2 from `az_clips.zip` + `records.csv` (§8), re-apply §5a/§5b, run B5 to 19,100, then B6. | Full-quality run; costs ~4–5 h GPU; needs GPU quota on some account. |

Either way, **use Save Version** so the result is not lost again.

---

## 8. Starting on a NEW Kaggle account (GPU-limited hand-off)

1. New account → New Notebook → **Settings → Accelerator = GPU T4 x2**, Internet ON.
2. `pip install -q "transformers==4.46.3" datasets accelerate soundfile librosa`.
3. Get the **corpus back in** (audio-only — transcripts must be regenerated, §3 B1):
   - Upload `~/az_clips.zip` (763 MB) as a **private Kaggle Dataset** (most robust, no Telegram needed),
     then unzip it to `/kaggle/working/clips/` in-session; **or**
   - re-mount the `tg_files.csv` dataset (must be **shared/duplicated** — private data is NOT accessible
     across accounts) and re-fetch clips from the Telegram channel with the bot token.
4. **Regenerate transcripts** with `openai/whisper-large-v3` (§3 B1 cell) → `transcripts.csv` → build the
   audiofolder (B2). Also persist them back via `apps/ml-engine/tools/import_transcripts.py` (durable!).
5. Re-clone `https://github.com/ylacombe/finetune-hf-vits.git`; build `monotonic_align`; convert the seed (B3); write the config (B4).
6. **Apply §5a + §5b patches**, clear `__pycache__`, then launch (B5).
7. When B5 hits 19,100 → run B6 (synth + zip) and **Save Version**.

---

## 9. Local references

| Path | What |
|---|---|
| `hackathon.md` | Track A/B plan, on-premise bank IVR |
| `run/colab_train_azlingo.ipynb` | reference Colab/GPU training notebook |
| `apps/ml-engine/` | the real product engine (separate from this Kaggle experiment) |
| `~/az_clips.zip` | 763 MB local copy of the clips (laptop) |
| `~/tg_files.csv.gz` | local corpus index |
