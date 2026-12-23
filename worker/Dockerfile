# The worker of Roam and Robe: one image for both. Built by deploy/compose.yaml, or from the repo's root:  docker build -f worker/Dockerfile -t home-worker .
FROM python:3.13-slim
ARG CLAUDE_VERSION=2.1.357
RUN apt-get update && apt-get install -y --no-install-recommends ghostscript nodejs npm ca-certificates tini tzdata && rm -rf /var/lib/apt/lists/* \
 && npm install -g --omit=dev "@anthropic-ai/claude-code@${CLAUDE_VERSION}" && npm cache clean --force \
 && pip install --no-cache-dir "numpy==2.3.5" "scipy==1.16.3" "pillow==12.1.1" "onnxruntime"
COPY runner /app/runner
COPY worker /app/worker
COPY robe/style /app/style
RUN useradd -u 1000 -m -d /home/worker worker && mkdir -p /state /shared /claude && chown worker:worker /state /shared /claude
ENV HOME=/home/worker CLAUDE_CONFIG_DIR=/claude CLAUDE_BIN=claude DISABLE_AUTOUPDATER=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    STATE_DIR=/state SHARED_DIR=/shared CUT_MODEL=/models/birefnet-general.onnx COMFY_GEN=/app/worker/comfy.py STYLE_DIR=/app/style \
    NTFY_TOPIC_FILE=/run/secrets/ntfy_topic RUNNER_KEY_FILE=/run/secrets/runner_key
USER worker
WORKDIR /state
HEALTHCHECK --interval=60s --timeout=10s --start-period=60s CMD ["python3", "/app/worker/worker.py", "health"]
ENTRYPOINT ["tini", "--", "python3", "/app/worker/worker.py"]
