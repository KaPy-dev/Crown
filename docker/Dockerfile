FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/opt/hf \
    SENTENCE_TRANSFORMERS_HOME=/opt/hf

FROM base AS builder

RUN apt-get update && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

RUN pip install --upgrade pip setuptools wheel \
    && pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu

RUN pip install \
    "fastapi==0.115.6" "uvicorn[standard]==0.34.0" "pydantic==2.10.4" \
    "pydantic-settings==2.7.0" "sqlalchemy[asyncio]==2.0.36" "asyncpg==0.30.0" \
    "alembic==1.14.0" "pgvector==0.3.6" "arq==0.26.3" "redis==5.2.1" \
    "httpx==0.28.1" "python-multipart==0.0.20" "structlog==24.4.0" \
    "pypdf==5.1.0" "python-docx==1.1.2" "sentence-transformers==3.3.1" "PyYAML==6.0.2"

ARG EMBEDDING_MODEL=intfloat/multilingual-e5-small
ARG PREFETCH_MODEL=1
RUN mkdir -p /opt/hf \
    && if [ "$PREFETCH_MODEL" = "1" ]; then \
         python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('${EMBEDDING_MODEL}', device='cpu')" ; \
       fi

FROM base AS runtime

RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 app

COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /opt/hf /opt/hf
ENV PATH="/opt/venv/bin:$PATH"

WORKDIR /srv
COPY --chown=app:app app ./app
COPY --chown=app:app migrations ./migrations
COPY --chown=app:app eval ./eval
COPY --chown=app:app data ./data
COPY --chown=app:app alembic.ini pyproject.toml ./
COPY --chown=app:app docker/entrypoint.sh /usr/local/bin/entrypoint.sh

RUN chmod +x /usr/local/bin/entrypoint.sh \
    && mkdir -p /data/raw && chown -R app:app /data /opt/hf

USER app
ENV PYTHONPATH=/srv

EXPOSE 8000
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
CMD ["api"]
