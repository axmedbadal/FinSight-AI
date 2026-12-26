# Python 3.11.15 satisfies the patched dependency floors (Python 3.11.5+ is
# required for soupsieve 4.x) and matches the verified CI interpreter. Python
# 3.10 remains supported for local use but cannot install several patched
# transitive releases.
FROM python:3.11.15-slim AS base

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        gcc libpq-dev && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

FROM base AS production

COPY . .

RUN mkdir -p data models logs output

EXPOSE 5000 5050

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:5000/healthz', timeout=3)" || exit 1

ENTRYPOINT ["python", "main.py"]
CMD ["monitor"]
