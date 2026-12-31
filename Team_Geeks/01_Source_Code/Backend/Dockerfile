# One image for migrate, api, scheduler and worker: only the command differs.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /srv

# curl is used by the healthcheck
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Fixed numeric user, so Kubernetes runAsNonRoot can verify it
RUN useradd --uid 10001 --create-home app

# Dependencies first: this layer is reused when only the code changes.
# --only-binary: fail with a clear message instead of trying to compile (slim has no compiler).
COPY requirements.txt constraints.txt ./
RUN pip install --only-binary=:all: -r requirements.txt

# .dockerignore decides what is in the build context.
# --chown here avoids a second "chown -R" layer that would store every file twice.
COPY --chown=app:app . .

# Folders the app writes to at runtime
RUN mkdir -p data/.cache eval/agents/sentinel/generated \
    && chown app:app /srv data data/.cache eval/agents/sentinel/generated

USER 10001
EXPOSE 8000

# Only meaningful for containers that serve HTTP (api, scheduler).
# The worker must disable it: it has no web server.
HEALTHCHECK --interval=15s --timeout=5s --start-period=60s --retries=5 \
    CMD curl -fs http://localhost:${PORT:-8000}/api/health || exit 1

# Default for single-container use. Compose/Kubernetes set their own command for each service.
CMD ["sh", "-c", "python -m scripts.prestart && exec gunicorn -c gunicorn.conf.py app.main:app"]
