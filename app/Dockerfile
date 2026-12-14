# --- Frontend build (Vite + Tailwind): produces public/static + manifest ---
FROM node:26-alpine@sha256:86e5f875d14818ce8131f24a3e8936c20694140045b8f03b645e60534852424e AS frontend

WORKDIR /build

COPY app/package.json app/package-lock.json app/vite.config.js app/vite_django_config.json ./
RUN npm ci

# Tailwind scans templates/apps/static for class names; frontend/ holds the entry points.
COPY app/frontend ./frontend
COPY app/static ./static
COPY app/templates ./templates
COPY app/apps ./apps

RUN npm run build

# --- Application ---
FROM python:3.14-slim@sha256:03d49e06b761277805c529646a538515c22d7b1e2240fc62b704b0e027a2ae2e

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    POETRY_VIRTUALENVS_CREATE=false \
    DJANGO_SETTINGS_MODULE=quillkeep.settings.prod \
    DATA_DIR=/data

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl gettext && curl -sSL https://install.python-poetry.org | python3 - && \
    rm -rf /var/lib/apt/lists/*

# The application runs unprivileged. /data (database, uploads, search index, generated
# secrets) and staticfiles are created here so that fresh named volumes inherit the owner.
RUN useradd --system --uid 1000 --create-home wiki && \
    mkdir -p /data /usr/src/app/staticfiles && \
    chown -R wiki:wiki /data /usr/src/app

WORKDIR /usr/src/app

COPY poetry.lock pyproject.toml /usr/src/app/

RUN /root/.local/bin/poetry install --no-interaction --no-ansi --no-root

COPY --chown=wiki:wiki app/ .

# Vite build output (served through collectstatic, see entrypoint.sh)
COPY --from=frontend --chown=wiki:wiki /build/public ./public

RUN sed -i 's/\r$//g' /usr/src/app/entrypoint.sh && chmod +x /usr/src/app/entrypoint.sh

USER wiki

VOLUME /data
EXPOSE 8000

# The first start runs migrations and builds the search index before gunicorn listens.
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 \
    CMD ["python", "/usr/src/app/healthcheck.py"]

ENTRYPOINT ["/usr/src/app/entrypoint.sh"]
