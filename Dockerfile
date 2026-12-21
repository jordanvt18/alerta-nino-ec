# syntax=docker/dockerfile:1.7

ARG TORCH_VARIANT=cpu
ARG PYTHON_VERSION=3.12

####################################
# Stage 1: Resolve & install deps
####################################
FROM python:${PYTHON_VERSION}-slim AS builder

ARG TORCH_VARIANT
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy

COPY --from=ghcr.io/astral-sh/uv:0.5.11 /uv /usr/local/bin/uv

WORKDIR /app

RUN apt-get update && \
    apt-get install -y --no-install-recommends curl && \
    rm -rf /var/lib/apt/lists/*

COPY pyproject.toml uv.lock README.md ./
COPY src ./src

# Install runtime dependencies (pyogrio/shapely/pyproj ship manylinux wheels)
RUN uv sync --frozen --no-dev && \
    if [ "${TORCH_VARIANT}" = "cu124" ]; then \
        uv pip install --no-cache --reinstall torch --index-url https://download.pytorch.org/whl/cu124; \
    fi

####################################
# Stage 2: Runtime (CPU / GPU)
####################################
FROM python:${PYTHON_VERSION}-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH=/app/src \
    KMP_DUPLICATE_LIB_OK=TRUE \
    OMP_NUM_THREADS=2 \
    MKL_NUM_THREADS=2

RUN apt-get update && \
    apt-get install -y --no-install-recommends curl && \
    rm -rf /var/lib/apt/lists/* && \
    useradd -m -u 1000 appuser

WORKDIR /app

COPY --from=builder --chown=appuser:appuser /app/.venv /app/.venv
COPY --chown=appuser:appuser src ./src
COPY --chown=appuser:appuser app ./app
COPY --chown=appuser:appuser data/processed ./data/processed
COPY --chown=appuser:appuser data/manifests ./data/manifests
COPY --chown=appuser:appuser models ./models
COPY --chown=appuser:appuser reports ./reports
COPY --chown=appuser:appuser docs ./docs
COPY --chown=appuser:appuser pyproject.toml README.md LICENSE ./

USER appuser

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=8s --start-period=25s --retries=3 \
    CMD curl -fsS http://localhost:8501/_stcore/health || exit 1

CMD ["streamlit", "run", "app/streamlit_app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]

####################################
# Stage 3: Dev / JupyterLab
####################################
FROM builder AS dev

RUN uv sync --frozen

COPY notebooks ./notebooks
COPY app ./app
COPY tests ./tests
COPY data/processed ./data/processed
COPY data/manifests ./data/manifests
COPY models ./models
COPY reports ./reports
COPY docs ./docs

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH=/app/src

EXPOSE 8888

CMD ["jupyter", "lab", "--ip=0.0.0.0", "--port=8888", "--no-browser", "--NotebookApp.token=alerta-nino-ec"]
