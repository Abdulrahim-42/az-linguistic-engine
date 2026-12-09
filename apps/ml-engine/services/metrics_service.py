"""Prometheus metrics + system resource monitoring for Grafana scraping.

Exposes GET /metrics in standard Prometheus exposition format:
- HTTP request counts and latency histograms
- TTS & STT inference counts, audio duration, and RTF (Real-Time Factor)
- Process CPU/RAM, disk, and optional CUDA GPU VRAM gauges
- Verified corpus sample & duration gauges (cached to keep scrapes cheap)
"""

import time
from pathlib import Path

import psutil
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

from services.config import ROOT_DIR

HTTP_REQUESTS_TOTAL = Counter(
    "az_http_requests_total",
    "Total HTTP requests handled by ml-engine",
    ["method", "path", "status"],
)
HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "az_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 15.0, 60.0),
)

TTS_REQUESTS_TOTAL = Counter(
    "az_tts_requests_total",
    "Total TTS synthesis requests by engine and status",
    ["engine", "status"],
)
TTS_RTF = Histogram(
    "az_tts_rtf",
    "TTS Real-Time Factor (processing_seconds / audio_seconds)",
    ["engine"],
    buckets=(0.02, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 5.0),
)

STT_REQUESTS_TOTAL = Counter(
    "az_stt_requests_total",
    "Total STT transcription requests by engine and status",
    ["engine", "status"],
)
STT_RTF = Histogram(
    "az_stt_rtf",
    "STT Real-Time Factor (processing_seconds / audio_seconds)",
    ["engine"],
    buckets=(0.02, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 5.0),
)

PROCESS_CPU_PERCENT = Gauge("az_process_cpu_percent", "ml-engine process CPU usage percent")
PROCESS_MEMORY_RSS_BYTES = Gauge("az_process_memory_rss_bytes", "ml-engine process resident memory bytes")
SYSTEM_MEMORY_AVAILABLE_BYTES = Gauge("az_system_memory_available_bytes", "Host available RAM bytes")
DISK_FREE_BYTES = Gauge("az_disk_free_bytes", "Free disk space in workspace bytes")
GPU_MEMORY_ALLOCATED_BYTES = Gauge("az_gpu_memory_allocated_bytes", "CUDA GPU allocated VRAM bytes")
GPU_MEMORY_TOTAL_BYTES = Gauge("az_gpu_memory_total_bytes", "CUDA GPU total VRAM bytes")

CORPUS_VERIFIED_SAMPLES = Gauge(
    "az_corpus_verified_samples",
    "Verified training-eligible samples by gender",
    ["gender"],
)
CORPUS_VERIFIED_SECONDS = Gauge(
    "az_corpus_verified_seconds_total",
    "Total verified YouTube audio seconds",
)

_PROCESS = psutil.Process()
_LAST_CORPUS_REFRESH = 0.0
_CORPUS_REFRESH_INTERVAL = 30.0


def observe_http(method: str, path: str, status: int, duration_s: float) -> None:
    HTTP_REQUESTS_TOTAL.labels(method=method, path=path, status=str(status)).inc()
    HTTP_REQUEST_DURATION_SECONDS.labels(method=method, path=path).observe(max(0.0, duration_s))


def observe_tts(engine: str, status: str, processing_s: float, audio_s: float = 0.0) -> None:
    TTS_REQUESTS_TOTAL.labels(engine=engine, status=status).inc()
    if audio_s > 0:
        TTS_RTF.labels(engine=engine).observe(processing_s / audio_s)


def observe_stt(engine: str, status: str, processing_s: float, audio_s: float = 0.0) -> None:
    STT_REQUESTS_TOTAL.labels(engine=engine, status=status).inc()
    if audio_s > 0:
        STT_RTF.labels(engine=engine).observe(processing_s / audio_s)


def refresh_resource_gauges() -> None:
    """Update CPU, RAM, disk, optional GPU, and cached corpus gauges."""
    global _LAST_CORPUS_REFRESH

    PROCESS_CPU_PERCENT.set(_PROCESS.cpu_percent(interval=None))
    PROCESS_MEMORY_RSS_BYTES.set(_PROCESS.memory_info().rss)
    SYSTEM_MEMORY_AVAILABLE_BYTES.set(psutil.virtual_memory().available)
    DISK_FREE_BYTES.set(psutil.disk_usage(str(Path(ROOT_DIR))).free)

    try:
        import torch  # noqa: PLC0411 — optional until GPU training stack installed

        if torch.cuda.is_available():
            GPU_MEMORY_ALLOCATED_BYTES.set(torch.cuda.memory_allocated(0))
            GPU_MEMORY_TOTAL_BYTES.set(torch.cuda.get_device_properties(0).total_memory)
        else:
            GPU_MEMORY_ALLOCATED_BYTES.set(0)
            GPU_MEMORY_TOTAL_BYTES.set(0)
    except ImportError:
        GPU_MEMORY_ALLOCATED_BYTES.set(0)
        GPU_MEMORY_TOTAL_BYTES.set(0)

    now = time.time()
    if now - _LAST_CORPUS_REFRESH >= _CORPUS_REFRESH_INTERVAL:
        _LAST_CORPUS_REFRESH = now
        try:
            from services.training_service import get_training_readiness  # noqa: PLC0411

            r = get_training_readiness()
            CORPUS_VERIFIED_SAMPLES.labels(gender="male").set(r.get("approved_male", 0))
            CORPUS_VERIFIED_SAMPLES.labels(gender="female").set(r.get("approved_female", 0))
            CORPUS_VERIFIED_SAMPLES.labels(gender="unknown").set(r.get("approved_unknown", 0))
            from services import youtube_pipeline_service  # noqa: PLC0411

            yt = youtube_pipeline_service.corpus_stats()
            CORPUS_VERIFIED_SECONDS.set(float(yt.get("verified_seconds") or 0.0))
        except Exception:
            pass


def render_metrics() -> tuple[bytes, str]:
    refresh_resource_gauges()
    return generate_latest(), CONTENT_TYPE_LATEST
