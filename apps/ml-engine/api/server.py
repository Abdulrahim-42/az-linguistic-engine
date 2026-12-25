from fastapi import Depends, FastAPI, File, Request, Response, UploadFile
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
import base64, logging, os, sys, time, traceback

# Make app-level progress logs (Gemini retries, ingest steps) visible in uvicorn output
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)

# Add parent directory to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

try:
    from tts.synthesize import synthesize_voice
    TTS_AVAILABLE = True
except ImportError as e:
    print(f"TTS import xətası: {e}")
    TTS_AVAILABLE = False
    
from services.analyzer_service import analyze_text, analyze_text_full
from services import api_key_service, corpus_analytics_service, gemini_service, metrics_service, monitor_service, stt_service, youtube_pipeline_service
from tts.frontend import prepare_for_tts
from services.dataset_consistency_service import (
    list_missing_processed_submissions,
    repair_missing_processed_submissions,
)
from services.final_engine_service import evaluate_final_gender_engine, finalize_gender_engine, get_final_gender_engine_state
from services.processing_service import process_next_job
from services.profile_memory_service import (
    build_aggregated_reference_manifest,
    list_learned_profiles,
)
from services.training_service import (
    export_aggregated_gender_training_manifest,
    export_approved_dataset_manifest,
    get_training_readiness,
    prepare_aggregated_gender_training_inputs,
    prepare_training_inputs,
)

class TTSReq(BaseModel):
    text: str
    voice: str = "female" # female.wav or male.wav
    profile_key: str = "default_female"
    speed: float = 1.0
    pitch: float = 1.0

class AnalyzeReq(BaseModel):
    text: str


class ProcessingJobResult(BaseModel):
    status: str
    message: str | None = None
    job_id: int | None = None
    submission_id: int | None = None
    error: str | None = None
    submission_status: str | None = None


class TrainingReadinessResult(BaseModel):
    ready_for_training: bool
    approved_total: int
    approved_male: int
    approved_female: int
    approved_unknown: int
    needs_review_total: int
    rejected_total: int
    thresholds: dict
    missing: dict
    message: str
    youtube: dict | None = None  # corpus_stats() — YouTube contribution info
    contrib: dict | None = None  # crowd vs youtube breakdown of approved_*


class TrainingManifestResult(BaseModel):
    dataset_version: str
    manifest_path: str
    sample_count: int


class AggregatedTrainingManifestResult(BaseModel):
    dataset_version: str
    manifest_path: str
    sample_count: int
    speaker_count: int
    gender: str
    aggregation_target: str


class TrainingPrepareResult(BaseModel):
    dataset_version: str
    prepared_dir: str
    metadata_csv_path: str
    manifest_copy_path: str
    summary_json_path: str
    prepared_sample_count: int
    skipped_sample_count: int
    hydrated_from_telegram_count: int = 0


class AggregatedTrainingPrepareResult(TrainingPrepareResult):
    gender: str
    aggregation_target: str
    speaker_count: int
    manifest_path: str


class TrainingPipelineRunResult(BaseModel):
    dataset_version: str
    run_dir: str
    sample_count: int
    speaker_count: int
    feature_artifact: str
    speaker_profiles_artifact: str
    voice_profile_memory_path: str
    run_summary_path: str


class LearnedProfileItem(BaseModel):
    profile_key: str
    label: str
    gender: str | None = None
    speaker_id: str | None = None
    dataset_version: str | None = None
    sample_count: int = 0
    learning_status: str | None = None
    trainer_metrics: dict | None = None


class LearnedProfilesResult(BaseModel):
    count: int
    profiles: list[LearnedProfileItem]


class AggregatedReferenceManifestResult(BaseModel):
    gender: str
    reference_count: int
    references: list[str]
    manifest_path: str | None = None


class DatasetConsistencyResult(BaseModel):
    gender: str | None = None
    missing_count: int
    repaired_count: int = 0
    needs_reprocessing_count: int = 0
    invalid_missing_processed_count: int = 0
    repaired: list[dict] = []
    needs_reprocessing: list[dict] = []
    invalid_missing_processed: list[dict] = []


class FinalEngineStatusResult(BaseModel):
    engine_key: str
    gender: str | None = None
    status: str
    reference_paths: list[str]
    training_dir: str | None = None
    dataset_version: str | None = None
    trainer_state_path: str | None = None
    training_manifest_path: str | None = None
    aggregated_engine_metrics_path: str | None = None
    progress_percent: float | None = None
    speaker_count: int | None = None
    sample_count: int | None = None
    final_engine_manifest_path: str | None = None


class FinalEngineEvaluationResult(BaseModel):
    engine_key: str
    gender: str | None = None
    status: str
    ready_for_deploy: bool
    readiness_level: str
    engine_score: float
    dataset_version: str | None = None
    training_dir: str | None = None
    final_engine_manifest_path: str | None = None
    evaluation_path: str | None = None
    reference_count: int = 0
    sample_count: int = 0
    speaker_count: int = 0
    score_breakdown: dict
    latest_metrics: dict
    speaker_training_metrics: dict
    risks: list[str]
    recommendations: list[str]
    evaluated_at: str | None = None


# --- YouTube + Gemini (owner-approved exception: sovereignty-position.md §8) ---

class YoutubeIngestReq(BaseModel):
    url: str
    max_segments: int = 0
    speaker_id: str = "youtube"
    purpose: str = "stt_only"
    prune_local: bool = True


class YoutubeBatchIngestReq(BaseModel):
    urls: list[str]
    max_segments: int = 0
    max_videos: int = 10
    speaker_id: str = "youtube"
    purpose: str = "stt_only"
    transcribe: bool = True
    prune_local: bool = True
    skip_existing: bool = True


class YoutubeBatchIngestResult(BaseModel):
    status: str
    sources_expanded: int = 0
    ingested: int = 0
    skipped_existing: int = 0
    failed: int = 0
    segments_kept: int = 0
    transcribed: int = 0
    results: list[dict] = []
    error: str | None = None


class YoutubeSegment(BaseModel):
    path: str
    duration_s: float | None = None
    passed_gate: bool = True
    rms: float | None = None
    peak: float | None = None
    transcript: str | None = None
    transcript_status: str | None = None
    storage_file_id: str | None = None
    storage_status: str | None = None


class YoutubeIngestResult(BaseModel):
    status: str
    url: str | None = None
    video_id: str | None = None
    title: str | None = None
    raw: str | None = None
    segments_kept: int = 0
    segments_total: int = 0
    provenance: str | None = None
    segments: list[YoutubeSegment] = []
    storage_enabled: bool = False
    uploaded: int = 0
    upload_failed: int = 0
    already_stored: int = 0
    note: str | None = None
    error: str | None = None


class YoutubeTranscribeReq(BaseModel):
    video_id: str
    limit: int | None = None
    force: bool = False


class YoutubeTranscribeResult(BaseModel):
    status: str
    video_id: str | None = None
    title: str | None = None
    total: int = 0
    transcribed: int = 0
    failed: int = 0
    message: str | None = None
    error: str | None = None


class TranscriptItem(BaseModel):
    video_id: str | None = None
    title: str | None = None
    path: str
    transcript: str = ""
    transcript_status: str | None = None
    duration_s: float | None = None
    storage_file_id: str | None = None
    speaker_gender: str | None = None
    speaker_gender_source: str | None = None


class TranscriptPendingResult(BaseModel):
    status: str
    total: int = 0
    items: list[TranscriptItem] = []
    error: str | None = None


class TranscriptVerifyReq(BaseModel):
    video_id: str
    path: str
    action: str  # approve | reject


class TranscriptEditReq(BaseModel):
    video_id: str
    path: str
    text: str


class TranscriptVerifyResult(BaseModel):
    status: str
    action: str | None = None
    video_id: str | None = None
    path: str | None = None
    transcript_status: str | None = None
    error: str | None = None


class TranscribeResult(BaseModel):
    status: str  # ok | not_configured | failed
    text: str | None = None
    error: str | None = None
    unverified: bool = True  # candidate until a human verifies (sovereignty §8)


class ParquetExportReq(BaseModel):
    dataset_version: str | None = None
    purpose_filter: str | None = None
    val_ratio: float = 0.1
    test_ratio: float = 0.1


class STTResult(BaseModel):
    status: str
    engine: str = "none"
    text: str | None = None
    normalized_text: str | None = None
    duration_s: float | None = None
    rtf: float | None = None
    error: str | None = None


app = FastAPI()


@app.middleware("http")
async def _prometheus_middleware(request: Request, call_next):
    started = time.time()
    response = await call_next(request)
    if request.url.path != "/metrics":
        metrics_service.observe_http(
            request.method,
            request.url.path,
            response.status_code,
            time.time() - started,
        )
    return response


@app.get("/metrics")
def prometheus_metrics():
    """Prometheus scrape endpoint for CPU/RAM/GPU, RTF, and corpus gauges."""
    payload, media_type = metrics_service.render_metrics()
    return Response(content=payload, media_type=media_type)

@app.post("/tts")
def tts(req: TTSReq, api_key: str | None = Depends(api_key_service.require_api_key)):
    api_key_service.verify_and_consume(api_key, endpoint="/tts", chars=len(req.text or ""))
    text = req.text
    voice = req.voice # "female" or "male"
    profile_key = req.profile_key
    
    # Base directory
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    
    # Logic for finding speaker_wav is handled inside synthesize_voice now (Cloudinary check)
    # We just pass None or specific file if we want local override
    speaker_wav = voice
    
    # Check local fallback if needed (optional)
    # local_voice_path = os.path.join(base_dir, "tts", "voices", f"{voice}.wav")
    # if os.path.exists(local_voice_path):
    #    speaker_wav = local_voice_path

    if TTS_AVAILABLE:
        try:
            print(f"Requesting synthesis for: {text[:20]}...")
            audio_file, engine_type = synthesize_voice(
                text,
                speaker_wav=speaker_wav,
                profile_key=profile_key,
            )
            
            if audio_file and os.path.exists(audio_file):
                with open(audio_file, "rb") as f:
                    b64 = base64.b64encode(f.read()).decode("utf-8")
                
                # Clean up
                try:
                    os.remove(audio_file)
                except:
                    pass
                
                return {
                    "audio_base64": b64,
                    "mime": "audio/wav",
                    "engine": engine_type,
                    "profile_key": profile_key,
                }
            else:
                print("Synthesis returned no file or file does not exist.")
                return {
                    "audio_base64": "",
                    "mime": "audio/wav",
                    "error": "No audio file generated",
                    "engine": "none",
                    "profile_key": profile_key,
                }
                
        except Exception as e:
            print("----------------------------------------------------------------")
            print(f"CRITICAL SYNTHESIS ERROR:")
            traceback.print_exc() # Print full stack trace
            print("----------------------------------------------------------------")
            return {
                "audio_base64": "",
                "mime": "audio/wav",
                "error": str(e),
                "engine": "none",
                "profile_key": profile_key,
            }
            
    return {
        "audio_base64": "",
        "mime": "audio/wav",
        "error": "TTS module not available",
        "engine": "none",
        "profile_key": profile_key,
    }

@app.post("/analyze")
def analyze(req: AnalyzeReq, api_key: str | None = Depends(api_key_service.require_api_key)):
    api_key_service.verify_and_consume(api_key, endpoint="/analyze", chars=len(req.text or ""))
    text = req.text
    return analyze_text(text)


@app.post("/analyze/full")
def analyze_full(req: AnalyzeReq, api_key: str | None = Depends(api_key_service.require_api_key)):
    """Full Azerbaijani linguistic analysis: phonetics, morphology, lexicology, syntax."""
    api_key_service.verify_and_consume(api_key, endpoint="/analyze/full", chars=len(req.text or ""))
    return analyze_text_full(req.text)


@app.post("/normalize")
def normalize_text_endpoint(req: AnalyzeReq, api_key: str | None = Depends(api_key_service.require_api_key)):
    """S0 Azerbaijani text normalization + IPA phoneme sequence."""
    api_key_service.verify_and_consume(api_key, endpoint="/normalize", chars=len(req.text or ""))
    return prepare_for_tts(req.text)


@app.get("/dataset/analytics")
def dataset_analytics():
    """Polars-powered corpus analytics across crowd + verified YouTube samples."""
    return corpus_analytics_service.summarize_corpus()


@app.get("/api/monitor")
def api_monitor():
    """Live JSON monitor: server RAM/CPU/disk, Gemini quota/cooldowns, per-video progress."""
    return monitor_service.get_system_monitor()


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard_html():
    """Built-in auto-refreshing web dashboard for developers & admins."""
    return HTMLResponse(content=monitor_service.render_dashboard_html())


@app.post("/dataset/export-parquet")
def dataset_export_parquet(req: ParquetExportReq):
    """Export deterministic Polars Parquet train/val/test splits for PyTorch training."""
    return corpus_analytics_service.export_parquet_splits(
        dataset_version=req.dataset_version,
        purpose_filter=req.purpose_filter,
        val_ratio=req.val_ratio,
        test_ratio=req.test_ratio,
    )


class CreateApiKeyReq(BaseModel):
    owner_email: str
    plan: str = "free"
    char_limit: int | None = None
    audio_sec_limit: float | None = None


@app.post("/admin/api-keys", dependencies=[Depends(api_key_service.require_admin_secret)])
def admin_create_api_key(req: CreateApiKeyReq):
    """Issue a new AzLingo API key (stores SHA-256 hash only)."""
    return api_key_service.create_api_key(
        owner_email=req.owner_email,
        plan=req.plan,
        char_limit=req.char_limit,
        audio_sec_limit=req.audio_sec_limit,
    )


@app.get("/admin/api-keys", dependencies=[Depends(api_key_service.require_admin_secret)])
def admin_list_api_keys():
    """List issued API keys and usage meters."""
    return {"keys": api_key_service.list_api_keys()}


@app.post("/admin/api-keys/{key_id}/revoke", dependencies=[Depends(api_key_service.require_admin_secret)])
def admin_revoke_api_key(key_id: int):
    """Revoke an API key."""
    return {"revoked": api_key_service.revoke_api_key(key_id), "key_id": key_id}


@app.post("/stt", response_model=STTResult)
async def stt_transcribe(file: UploadFile = File(...), api_key: str | None = Depends(api_key_service.require_api_key)):
    """Offline sovereign Azerbaijani STT using local Whisper/Wav2Vec2 weights."""
    data = await file.read()
    # Estimate audio seconds safely (16kHz mono 16-bit PCM fallback if headerless)
    est_sec = max(1.0, len(data) / 32000.0)
    api_key_service.verify_and_consume(api_key, endpoint="/stt", audio_seconds=est_sec)
    return STTResult(**stt_service.transcribe_audio_bytes(data))


@app.post("/jobs/process-next", response_model=ProcessingJobResult)
def process_next(submission_id: int | None = None):
    return process_next_job(submission_id=submission_id)


@app.get("/training/readiness", response_model=TrainingReadinessResult)
def training_readiness():
    yt = None
    try:
        # YouTube corpus: verified segments merge into readiness (gender-labeled)
        yt = youtube_pipeline_service.corpus_stats()
    except Exception:
        traceback.print_exc()
    result = get_training_readiness(yt=yt)
    result["youtube"] = yt
    return result


@app.post("/training/export-manifest", response_model=TrainingManifestResult)
def export_training_manifest(dataset_version: str | None = None):
    return export_approved_dataset_manifest(dataset_version=dataset_version)


@app.post("/training/export-aggregated-manifest/{gender}", response_model=AggregatedTrainingManifestResult)
def export_aggregated_training_manifest(gender: str, dataset_version: str | None = None):
    return export_aggregated_gender_training_manifest(gender=gender, dataset_version=dataset_version)


@app.post("/training/prepare-inputs", response_model=TrainingPrepareResult)
def training_prepare_inputs(
    manifest_path: str | None = None,
    dataset_version: str | None = None,
):
    return prepare_training_inputs(
        manifest_path=manifest_path,
        dataset_version=dataset_version,
    )


@app.post("/training/prepare-aggregated-inputs/{gender}", response_model=AggregatedTrainingPrepareResult)
def training_prepare_aggregated_inputs(gender: str, dataset_version: str | None = None):
    return prepare_aggregated_gender_training_inputs(gender=gender, dataset_version=dataset_version)


@app.post("/training/pipeline/run", response_model=TrainingPipelineRunResult)
def training_pipeline_run(
    manifest_path: str | None = None,
    dataset_version: str | None = None,
    prepared_dir: str | None = None,
):
    return run_custom_training_pipeline(
        manifest_path=manifest_path,
        dataset_version=dataset_version,
        prepared_dir=prepared_dir,
    )


@app.get("/profiles/learned", response_model=LearnedProfilesResult)
def learned_profiles():
    profiles = list_learned_profiles()
    return {
        "count": len(profiles),
        "profiles": profiles,
    }


@app.post("/references/{gender}", response_model=AggregatedReferenceManifestResult)
def rebuild_aggregated_reference_manifest(gender: str):
    return build_aggregated_reference_manifest(gender)


@app.get("/engine/final/{gender}", response_model=FinalEngineStatusResult)
def final_engine_status(gender: str):
    return get_final_gender_engine_state(gender)


@app.post("/engine/finalize/{gender}", response_model=FinalEngineStatusResult)
def finalize_engine(gender: str):
    return finalize_gender_engine(gender)


@app.get("/engine/evaluate/{gender}", response_model=FinalEngineEvaluationResult)
def evaluate_engine(gender: str):
    return evaluate_final_gender_engine(gender)


@app.get("/dataset/missing-processed", response_model=list[dict])
def dataset_missing_processed(gender: str | None = None):
    return list_missing_processed_submissions(gender=gender)


@app.post("/dataset/repair-missing-processed", response_model=DatasetConsistencyResult)
def dataset_repair_missing_processed(gender: str | None = None):
    return repair_missing_processed_submissions(gender=gender)


# --- YouTube + Gemini endpoints ---

@app.post("/youtube/ingest", response_model=YoutubeIngestResult)
def youtube_ingest(req: YoutubeIngestReq):
    """Download a YouTube URL and split it into segments (tools/youtube_ingest.py)."""
    try:
        return youtube_pipeline_service.ingest_url(
            req.url,
            max_segments=req.max_segments,
            speaker_id=req.speaker_id,
            purpose=req.purpose,
            prune_local=req.prune_local,
        )
    except Exception as exc:
        traceback.print_exc()
        return YoutubeIngestResult(status="failed", url=req.url, error=str(exc)[:500])


@app.post("/youtube/ingest-batch", response_model=YoutubeBatchIngestResult)
def youtube_ingest_batch(req: YoutubeBatchIngestReq):
    """Expand playlists/channels/multiple URLs and ingest into Telegram storage."""
    try:
        return YoutubeBatchIngestResult(
            **youtube_pipeline_service.ingest_batch(
                req.urls,
                max_segments=req.max_segments,
                max_videos=req.max_videos,
                speaker_id=req.speaker_id,
                purpose=req.purpose,
                transcribe=req.transcribe,
                prune_local=req.prune_local,
                skip_existing=req.skip_existing,
            )
        )
    except Exception as exc:
        traceback.print_exc()
        return YoutubeBatchIngestResult(status="failed", error=str(exc)[:500])


@app.post("/youtube/transcribe", response_model=YoutubeTranscribeResult)
def youtube_transcribe(req: YoutubeTranscribeReq):
    """Gemini-transcribe all kept segments of an ingested video (candidate text)."""
    result = youtube_pipeline_service.transcribe_video(
        req.video_id, limit=req.limit, force=req.force
    )
    return YoutubeTranscribeResult(**result)


@app.get("/youtube/transcripts/pending", response_model=TranscriptPendingResult)
def youtube_transcripts_pending(limit: int = 300):
    """Segments whose Gemini text still needs human verification (§8 gate)."""
    try:
        return TranscriptPendingResult(**youtube_pipeline_service.pending_transcripts(limit))
    except Exception as exc:
        traceback.print_exc()
        return TranscriptPendingResult(status="failed", error=str(exc)[:500])


@app.post("/youtube/transcripts/verify", response_model=TranscriptVerifyResult)
def youtube_transcript_verify(req: TranscriptVerifyReq):
    """Human verify: approve → verified_human; reject → text erased (re-transcribable)."""
    try:
        return TranscriptVerifyResult(
            **youtube_pipeline_service.verify_transcript(req.video_id, req.path, req.action)
        )
    except Exception as exc:
        traceback.print_exc()
        return TranscriptVerifyResult(status="failed", error=str(exc)[:500])


@app.post("/youtube/transcripts/edit", response_model=TranscriptVerifyResult)
def youtube_transcript_edit(req: TranscriptEditReq):
    """Human edit: save corrected transcript and mark verified_human."""
    try:
        return TranscriptVerifyResult(
            **youtube_pipeline_service.edit_transcript(req.video_id, req.path, req.text)
        )
    except Exception as exc:
        traceback.print_exc()
        return TranscriptVerifyResult(status="failed", error=str(exc)[:500])


class TranscriptBulkVerifyReq(BaseModel):
    video_id: str


@app.post("/youtube/transcripts/verify-video")
def youtube_transcript_verify_video(req: TranscriptBulkVerifyReq):
    """Bulk-approve all transcribed segments for one video_id."""
    try:
        return youtube_pipeline_service.verify_video_bulk(req.video_id)
    except Exception as exc:
        traceback.print_exc()
        return {"status": "failed", "error": str(exc)[:500]}


class GenderAutoReq(BaseModel):
    video_id: str | None = None  # None = all unlabeled videos


class GenderAutoResult(BaseModel):
    status: str
    attempted: int = 0
    labeled: int = 0
    details: list[dict] = []
    error: str | None = None


class GenderSetReq(BaseModel):
    video_id: str
    gender: str  # male | female | unknown


class GenderSetResult(BaseModel):
    status: str
    video_id: str | None = None
    speaker_gender: str | None = None
    source: str | None = None
    error: str | None = None


class UnlabeledVideosResult(BaseModel):
    status: str
    videos: list[dict] = []
    error: str | None = None


@app.post("/youtube/gender/autolabel", response_model=GenderAutoResult)
def youtube_gender_autolabel(req: GenderAutoReq):
    """Gemini auto-labels speaker gender per video (2-sample consensus, §8)."""
    try:
        return GenderAutoResult(**youtube_pipeline_service.auto_label_gender(req.video_id))
    except Exception as exc:
        traceback.print_exc()
        return GenderAutoResult(status="failed", error=str(exc)[:500])


@app.post("/youtube/videos/gender", response_model=GenderSetResult)
def youtube_video_gender(req: GenderSetReq):
    """Manual (human) gender decision for one video."""
    try:
        return GenderSetResult(
            **youtube_pipeline_service.set_video_gender(req.video_id, req.gender)
        )
    except Exception as exc:
        traceback.print_exc()
        return GenderSetResult(status="failed", error=str(exc)[:500])


@app.get("/youtube/videos/unlabeled", response_model=UnlabeledVideosResult)
def youtube_videos_unlabeled():
    """Videos with kept segments but no speaker_gender decision yet."""
    try:
        return UnlabeledVideosResult(
            status="ok", videos=youtube_pipeline_service.unlabeled_videos()
        )
    except Exception as exc:
        traceback.print_exc()
        return UnlabeledVideosResult(status="failed", error=str(exc)[:500])


class RandomClipResult(BaseModel):
    status: str
    video_id: str | None = None
    title: str | None = None
    path: str | None = None
    storage_file_id: str | None = None
    duration_s: float | None = None
    error: str | None = None


@app.get("/youtube/videos/{video_id}/random-clip", response_model=RandomClipResult)
def youtube_random_clip(video_id: str):
    """Random kept segment of a video (file on disk) — bot listen button."""
    try:
        return RandomClipResult(**youtube_pipeline_service.random_clip(video_id))
    except Exception as exc:
        traceback.print_exc()
        return RandomClipResult(status="failed", error=str(exc)[:500])


class STTCheckReq(BaseModel):
    video_id: str


class STTCheckResult(BaseModel):
    status: str
    video_id: str | None = None
    path: str | None = None
    storage_file_id: str | None = None
    duration_s: float | None = None
    engine: str = "none"
    text: str | None = None
    error: str | None = None


@app.post("/youtube/stt-check", response_model=STTCheckResult)
def youtube_stt_check(req: STTCheckReq):
    """Random clip of the video → local sovereign Whisper → transcript.

    Powers the bot's «STT Yoxla» button. No foreign API — same offline
    stt_service behind POST /stt.
    """
    try:
        clip = youtube_pipeline_service.random_clip(req.video_id)
        if clip.get("status") != "ok":
            return STTCheckResult(status="failed", video_id=req.video_id, error=clip.get("error"))
        with open(clip["path"], "rb") as handle:
            data = handle.read()
        stt = stt_service.transcribe_audio_bytes(data)
        return STTCheckResult(
            status=stt.get("status", "failed"),
            video_id=req.video_id,
            path=clip.get("path"),
            storage_file_id=clip.get("storage_file_id"),
            duration_s=clip.get("duration_s"),
            engine=stt.get("engine", "none"),
            text=stt.get("text"),
            error=stt.get("error"),
        )
    except Exception as exc:
        traceback.print_exc()
        return STTCheckResult(status="failed", video_id=req.video_id, error=str(exc)[:500])


class PurposeSetReq(BaseModel):
    video_id: str
    purpose: str  # stt_only | tts_and_stt


@app.get("/youtube/videos")
def youtube_videos_all():
    """List all ingested YouTube videos with gender, purpose, and progress."""
    try:
        return {"status": "ok", "videos": youtube_pipeline_service.list_all_videos()}
    except Exception as exc:
        traceback.print_exc()
        return {"status": "failed", "videos": [], "error": str(exc)[:500]}


@app.post("/youtube/videos/purpose")
def youtube_video_purpose(req: PurposeSetReq):
    """Set video training purpose (stt_only vs tts_and_stt)."""
    try:
        return youtube_pipeline_service.set_video_purpose(req.video_id, req.purpose)
    except Exception as exc:
        traceback.print_exc()
        return {"status": "failed", "error": str(exc)[:500]}


class VideoDeleteReq(BaseModel):
    video_id: str


@app.post("/youtube/videos/delete")
def youtube_video_delete(req: VideoDeleteReq):
    """Permanently delete one ingested video (Telegram channel audio + metadata)."""
    try:
        return youtube_pipeline_service.delete_video(req.video_id)
    except Exception as exc:
        traceback.print_exc()
        return {"status": "failed", "error": str(exc)[:500]}


@app.post("/youtube/videos/remove-flagged")
def youtube_video_remove_flagged(req: VideoDeleteReq):
    """Remove only a video's QC-flagged segments (audio + metadata), keeping the good ones."""
    try:
        return youtube_pipeline_service.remove_flagged_segments(req.video_id)
    except Exception as exc:
        traceback.print_exc()
        return {"status": "failed", "error": str(exc)[:500]}


@app.get("/youtube/qc-sample")
def youtube_qc_sample(n: int = 20, seed: int | None = None):
    """Random `verified_machine` clips (audio file_id + stored text) for a human QC spot-check."""
    try:
        return youtube_pipeline_service.qc_sample(n=n, seed=seed)
    except Exception as exc:
        traceback.print_exc()
        return {"status": "failed", "error": str(exc)[:500]}


@app.post("/transcribe/file", response_model=TranscribeResult)
def transcribe_file(req: AnalyzeReq):
    """Transcribe a local audio file (path in req.text)."""
    if not gemini_service.is_configured():
        return TranscribeResult(status="not_configured", error="GEMINI_API_KEY not set in .env")
    result = gemini_service.transcribe_file(req.text)
    if result.get("ok"):
        return TranscribeResult(status="ok", text=result["text"])
    return TranscribeResult(status="failed", error=result.get("error"))


@app.post("/transcribe/upload", response_model=TranscribeResult)
async def transcribe_upload(file: UploadFile = File(...)):
    """Transcribe uploaded audio bytes (used for crowd voices before TG storage)."""
    if not gemini_service.is_configured():
        return TranscribeResult(status="not_configured", error="GEMINI_API_KEY not set in .env")
    data = await file.read()
    mime = file.content_type or "application/octet-stream"
    result = gemini_service.transcribe_bytes(data, mime)
    if result.get("ok"):
        return TranscribeResult(status="ok", text=result["text"])
    return TranscribeResult(status="failed", error=result.get("error"))
