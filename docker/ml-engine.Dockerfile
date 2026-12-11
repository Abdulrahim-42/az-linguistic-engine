FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    HF_TELEMETRY_DISABLED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg libsndfile1 curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app/apps/ml-engine

COPY apps/ml-engine/requirements-lite.txt /tmp/requirements-lite.txt
RUN pip install --no-cache-dir -r /tmp/requirements-lite.txt && \
    pip install --no-cache-dir \
      "torch>=2.3.0" \
      "transformers==4.46.3" \
      "accelerate>=0.34.0" \
      "jiwer>=3.0.0" \
      "protobuf>=4.25.0"

COPY apps/ml-engine /app/apps/ml-engine

EXPOSE 5001
CMD ["python", "-m", "uvicorn", "api.server:app", "--host", "0.0.0.0", "--port", "5001"]