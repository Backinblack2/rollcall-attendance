FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEEPFACE_BACKEND_ENGINE=pytorch \
    DEEPFACE_HOME=/opt/models \
    TF_CPP_MIN_LOG_LEVEL=2 \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    MALLOC_ARENA_MAX=2

WORKDIR /app
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY scripts/warmup.py ./scripts/warmup.py
# Bake the model into the image. A failed download fails the build instead of
# producing a deployment that silently cannot recognize faces.
RUN python -m scripts.warmup

EXPOSE 10000
# One worker is required: operator tokens and camera confirmations are in memory.
# Render terminates TLS and supplies the external port and forwarded protocol.
CMD ["sh", "-c", "exec python -m uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1 --proxy-headers --forwarded-allow-ips='*' --no-access-log --ws-max-size 600000 --ws-max-queue 1"]
