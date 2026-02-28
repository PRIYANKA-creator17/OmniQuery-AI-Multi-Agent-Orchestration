# ---- Stage 1: Build + data bootstrap ----
FROM python:3.12-slim AS builder

WORKDIR /app

RUN apt-get update && \
    apt-get install -y --no-install-recommends gcc g++ && \
    rm -rf /var/lib/apt/lists/*

COPY pyproject.toml ./
RUN pip install --no-cache-dir -e ".[data]"

COPY . .

# Generate all synthetic data at build time (deterministic, cached by Docker layer)
RUN python -m data.bootstrap.generate_ecommerce && \
    python -m data.bootstrap.generate_docs && \
    python -m data.bootstrap.build_indices

# ---- Stage 2: Production runtime ----
FROM python:3.12-slim AS runtime

WORKDIR /app

# Copy installed packages and app from builder
COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin
COPY --from=builder /app /app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --retries=3 --start-period=60s \
    CMD python -c "import httpx; r=httpx.get('http://localhost:8000/health'); exit(0 if r.status_code==200 else 1)"

ENV OMNIQUERY_LLM__BASE_URL=http://ollama:11434

CMD ["python", "-m", "api.main"]
