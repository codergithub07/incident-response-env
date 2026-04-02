# IT Incident Response OpenEnv — Docker image
# Builds a lightweight FastAPI server exposing the environment.
#
# Build (from repo root):
#   docker build -t incident-response-env:latest -f server/Dockerfile .
#
# Run:
#   docker run -p 8000:8000 incident-response-env:latest
#
# Validate:
#   openenv validate --url http://localhost:8000

FROM python:3.11-slim

LABEL org.opencontainers.image.title="IT Incident Response OpenEnv"
LABEL org.opencontainers.image.description="SRE incident triage/diagnosis/resolution environment for RL agent training"

# System deps
RUN apt-get update && \
    apt-get install -y --no-install-recommends curl && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python deps first (layer-cached)
COPY server/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy the full project
COPY . /app

# PYTHONPATH so `from models import ...` works from /app
ENV PYTHONPATH="/app:$PYTHONPATH"

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -sf -X POST http://localhost:8000/reset \
        -H "Content-Type: application/json" \
        -d '{}' || exit 1

CMD ["uvicorn", "server.app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
