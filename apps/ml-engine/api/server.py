from fastapi import FastAPI
from pydantic import BaseModel
import base64, os, sys, traceback

# Add parent directory to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

try:
    from tts.synthesize import synthesize_voice
    TTS_AVAILABLE = True
except ImportError as e:
    print(f"TTS import xətası: {e}")
    TTS_AVAILABLE = False
    
from services.analyzer_service import analyze_text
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

app = FastAPI()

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
    return get_training_readiness()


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
