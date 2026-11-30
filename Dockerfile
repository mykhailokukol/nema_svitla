FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

ARG INSTALL_DEV=false
COPY requirements.txt requirements-dev.txt ./
RUN if [ "$INSTALL_DEV" = "true" ]; then pip install -r requirements-dev.txt; \
    else pip install -r requirements.txt; fi

# /data is the SQLite volume mount point; a fresh named volume inherits this ownership.
RUN useradd --uid 1000 --create-home app && mkdir /data && chown app /data
COPY bot ./bot
USER app

CMD ["python", "-m", "bot"]
