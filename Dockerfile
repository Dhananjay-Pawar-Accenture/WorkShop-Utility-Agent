# Stage 1: build the React UI (relative asset URLs, served under /workshop-agent/)
FROM node:20-slim AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: API + built UI
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    HF_HOME=/opt/hf \
    WORKSHOP_API_HOST=0.0.0.0 WORKSHOP_API_PORT=8000 \
    WORKSHOP_DATA_DIR=/data WORKSHOP_DB=/data/workshop.db \
    FRONTEND_DIST=/app/frontend/dist
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
RUN pip install .
# Bake the Whisper model into the image so the first transcription needs no internet access.
RUN python -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8')"
COPY --from=ui /ui/dist ./frontend/dist
RUN useradd -u 1000 -m app && mkdir -p /data && chown -R 1000:1000 /data /opt/hf
USER 1000
EXPOSE 8000
CMD ["python", "-m", "workshop_agent.server.app"]
