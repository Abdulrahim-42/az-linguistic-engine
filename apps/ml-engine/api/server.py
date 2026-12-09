from fastapi import FastAPI, File, Request, Response, UploadFile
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
    
from services.analyzer_service import analyze_text
from services import corpus_analytics_service, gemini_service, metrics_service, stt_service, youtube_pipeline_service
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
from services.synthesis_training_service import (
    prepare_aggregated_synthesis_training_bundle,
    prepare_synthesis_training_bundle,
)
from services.synthesis_trainer_service import inspect_synthesis_trainer_status, run_synthesis_trainer_stub
from services.training_service import (
    create_training_job,
    export_aggregated_gender_training_manifest,
    export_approved_dataset_manifest,
    get_training_readiness,
    list_recent_training_jobs,
    prepare_aggregated_gender_training_inputs,
    prepare_training_inputs,
)
from pipeline.orchestrator import run_custom_training_pipeline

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


class TrainingJobReq(BaseModel):
    model_name: str = "az_speech_base"
    dataset_version: str | None = None
    requested_by: str = "system"


class TrainingJobResult(BaseModel):
    status: str
    message: str | None = None
    training_job_id: int | None = None
    model_name: str | None = None
    dataset_version: str | None = None
    total_samples: int = 0
    readiness: dict | None = None
    manifest_path: str | None = None
    prepared_dir: str | None = None
    metadata_csv_path: str | None = None
    pipeline_run_dir: str | None = None
    training_dir: str | None = None
    trainer_state_path: str | None = None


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


class TrainingStatusJob(BaseModel):
    id: int | None = None
    model_name: str | None = None
    dataset_version: str | None = None
    status: str | None = None
    trigger_source: str | None = None
    requested_by: str | None = None
    total_samples: int = 0
    processed_samples: int = 0
    created_at: str | None = None
    started_at: str | None = None
    completed_at: str | None = None


class TrainingStatusResult(BaseModel):
    count: int
    jobs: list[TrainingStatusJob]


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


class SynthesisTrainingBundleResult(BaseModel):
    dataset_version: str
    training_dir: str
    checkpoints_dir: str
    training_manifest_path: str
    speaker_map_path: str
    train_config_path: str
    speaker_count: int
    sample_count: int


class SynthesisTrainerRunResult(BaseModel):
    dataset_version: str
    training_dir: str
    trainer_state_path: str
    checkpoint_state_path: str
    trainer_registry_path: str
    status: str
    speaker_count: int
    sample_count: int
    batch_size: int
    target_epochs: int
    batches_per_epoch: int
    total_planned_steps: int
    completed_global_steps: int
    resumed_from_checkpoint: bool
    previous_global_step: int
    simulated_new_steps: int
    profile_memory_path: str | None = None
    aggregated_engine_metrics_path: str | None = None


class SynthesisTrainerStatusResult(BaseModel):
    dataset_version: str
    training_dir: str
    status: str
    progress_percent: float
    current_epoch: int
    current_batch_in_epoch: int
    global_step: int
    target_epochs: int
    batches_per_epoch: int
    sample_count: int
    speaker_count: int
    resumed_from_checkpoint: bool
    latest_metrics: dict
    trainer_state_path: str
    checkpoint_state_path: str
    trainer_registry_path: str
    updated_at: str | None = None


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
    max_segments: int = 150
    speaker_id: str = "youtube"
    purpose: str = "stt_only"
    prune_local: bool = False


class YoutubeBatchIngestReq(BaseModel):
    urls: list[str]
    max_segments: int = 150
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
    duration_s: float | None = None
    storage_file_id: str | None = None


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
def tts(req: TTSReq):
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
def analyze(req: AnalyzeReq):
    text = req.text
    return analyze_text(text)


@app.post("/normalize")
def normalize_text_endpoint(req: AnalyzeReq):
    """S0 Azerbaijani text normalization + IPA phoneme sequence."""
    return prepare_for_tts(req.text)


@app.get("/dataset/analytics")
def dataset_analytics():
    """Polars-powered corpus analytics across crowd + verified YouTube samples."""
    return corpus_analytics_service.summarize_corpus()


@app.post("/dataset/export-parquet")
def dataset_export_parquet(req: ParquetExportReq):
    """Export deterministic Polars Parquet train/val/test splits for PyTorch training."""
    return corpus_analytics_service.export_parquet_splits(
        dataset_version=req.dataset_version,
        purpose_filter=req.purpose_filter,
        val_ratio=req.val_ratio,
        test_ratio=req.test_ratio,
    )


@app.post("/stt", response_model=STTResult)
async def stt_transcribe(file: UploadFile = File(...)):
    """Offline sovereign Azerbaijani STT using local Whisper/Wav2Vec2 weights."""
    data = await file.read()
    return STTResult(**stt_service.transcribe_audio_bytes(data))


@app.post("/jobs/process-next", response_model=ProcessingJobResult)
def process_next(submission_id: int | None = None):
    return process_next_job(submission_id=submission_id)


@app.post("/training/create-job", response_model=TrainingJobResult)
def create_training(req: TrainingJobReq):
    return create_training_job(
        model_name=req.model_name,
        dataset_version=req.dataset_version,
        requested_by=req.requested_by,
    )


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


@app.get("/training/status", response_model=TrainingStatusResult)
def training_status(limit: int = 5):
    return list_recent_training_jobs(limit=limit)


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


@app.post("/synthesis/training/prepare", response_model=SynthesisTrainingBundleResult)
def synthesis_training_prepare(
    dataset_version: str | None = None,
    run_summary_path: str | None = None,
):
    return prepare_synthesis_training_bundle(
        dataset_version=dataset_version,
        run_summary_path=run_summary_path,
    )


@app.post("/synthesis/training/prepare-aggregated/{gender}", response_model=SynthesisTrainingBundleResult)
def synthesis_training_prepare_aggregated(
    gender: str,
    dataset_version: str | None = None,
):
    return prepare_aggregated_synthesis_training_bundle(
        gender=gender,
        dataset_version=dataset_version,
    )


@app.post("/synthesis/trainer/run", response_model=SynthesisTrainerRunResult)
def synthesis_trainer_run(
    dataset_version: str | None = None,
    run_summary_path: str | None = None,
    training_dir: str | None = None,
):
    return run_synthesis_trainer_stub(
        dataset_version=dataset_version,
        run_summary_path=run_summary_path,
        training_dir=training_dir,
    )


@app.get("/synthesis/trainer/status", response_model=SynthesisTrainerStatusResult)
def synthesis_trainer_status(
    dataset_version: str | None = None,
    training_dir: str | None = None,
):
    return inspect_synthesis_trainer_status(
        dataset_version=dataset_version,
        training_dir=training_dir,
    )


# --- YouTube + Gemini endpoints (owner-approved exception: sovereignty §8) ---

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
