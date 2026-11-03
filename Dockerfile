# Quote API container (phase 9).
# Build:  docker compose build api        Start: docker compose up -d api
# The image holds only the code the API and the mailer run (common, pricing_engine,
# quote_api, mailer) and config/api.yaml; settings and secrets come from the environment (.env via compose).

FROM python:3.12.10-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    TZ=Europe/Berlin

WORKDIR /app

# Text libraries for WeasyPrint (PDF quotes, phase 11): Pango/HarfBuzz lay out the text,
# DejaVu fonts cover German umlauts; no other system packages.
RUN apt-get update     && apt-get install -y --no-install-recommends         libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core     && rm -rf /var/lib/apt/lists/*

# Dependencies first: this layer is reused as long as requirements-api.txt is unchanged.
COPY requirements-api.txt .
RUN pip install -r requirements-api.txt

# A user without rights: the API never runs as root inside the container.
RUN groupadd --system app && useradd --system --gid app --no-log-init --home-dir /app app

COPY common/ common/
COPY pricing_engine/ pricing_engine/
COPY quote_api/ quote_api/
# the e-mail sender (phase 12) runs from the same image in its own container
COPY mailer/ mailer/
COPY config/api.yaml config/api.yaml

# generated quote documents (a folder of the host is mounted here, see docker-compose.yml)
RUN mkdir -p /app/quotes && chown app:app /app/quotes

USER app
EXPOSE 8000

# Docker marks the container unhealthy when /health stops answering.
HEALTHCHECK --interval=30s --timeout=3s --start-period=15s --retries=3 \
    CMD ["python", "-c", "import urllib.request, sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status == 200 else 1)"]

# One worker: rate limit counters and the snapshot cache live in this process.
CMD ["uvicorn", "quote_api.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]
