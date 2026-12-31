# syntax=docker/dockerfile:1
#
# Multi-stage, non-root production image.
# Python 3.11.18 satisfies the patched dependency floors (Python 3.11.5+ is
# required for soupsieve 4.x) and matches the verified CI interpreter. The
# Debian 13 (trixie) slim base is pinned by digest so rebuilds use the reviewed
# base image manifest; refresh the digest deliberately when rotating the base
# image (see SECURITY.md security-refresh policy).
FROM python:3.11.18-slim-trixie@sha256:460ebf263e489b10d56154d7e3f4380623a3dbbb28c1c71d49a0a9766864801d AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app

# Build toolchain exists only in the builder stage and never ships in runtime.
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        gcc libpq-dev && \
    apt-get upgrade -y --no-install-recommends && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
# Keep packaging tools current in the virtualenv: setuptools 84.2.1 vendors
# patched jaraco.context 6.1.0 and no longer embeds vulnerable wheel copies.
RUN python -m venv /opt/venv && \
    /opt/venv/bin/pip install --no-cache-dir --upgrade \
        "pip>=26.3.1" "setuptools>=84.2.1" "wheel>=0.48.0" && \
    /opt/venv/bin/pip install --no-cache-dir -r requirements.txt && \
    /opt/venv/bin/pip check


FROM python:3.11.18-slim-trixie@sha256:460ebf263e489b10d56154d7e3f4380623a3dbbb28c1c71d49a0a9766864801d AS production

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app

# Minimal runtime libraries only (libgomp1 for PyTorch/NumPy, libpq5 for
# PostgreSQL client support); compilers and -dev headers stay in the builder.
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        ca-certificates libgomp1 libpq5 && \
    apt-get upgrade -y --no-install-recommends && \
    rm -rf /var/lib/apt/lists/*

# The application runs exclusively from /opt/venv (which has current, patched
# packaging tools). Remove the base image's system packaging tools and
# ensurepip bundled wheels so older system/vendored copies cannot ship in the
# runtime filesystem or be flagged by image scanners.
RUN rm -rf /usr/local/lib/python3.11/ensurepip \
           /usr/local/lib/python3.11/site-packages/pip \
           /usr/local/lib/python3.11/site-packages/pip-*.dist-info \
           /usr/local/lib/python3.11/site-packages/setuptools \
           /usr/local/lib/python3.11/site-packages/setuptools-*.dist-info \
           /usr/local/lib/python3.11/site-packages/wheel \
           /usr/local/lib/python3.11/site-packages/wheel-*.dist-info \
           /usr/local/lib/python3.11/site-packages/pkg_resources \
           /usr/local/lib/python3.11/site-packages/pkg_resources-*.dist-info \
           /usr/local/lib/python3.11/site-packages/_distutils_hack \
           /usr/local/bin/pip* /usr/local/bin/easy_install* \
           /root/.cache

# Dedicated unprivileged runtime account with no login shell.
RUN groupadd --system --gid 10001 finsight && \
    useradd --system --uid 10001 --gid finsight \
        --home-dir /app --shell /usr/sbin/nologin finsight && \
    mkdir -p /app/data /app/models /app/logs /app/output && \
    chown -R finsight:finsight /app

COPY --from=builder --chown=finsight:finsight /opt/venv /opt/venv

# The runtime never installs packages; dependency consistency is checked with
# `pip check` in the builder stage. Remove pip from the runtime venv: besides
# being unnecessary attack surface, pip vendors pkg_resources and records
# setuptools==70.3.0 in pip/_vendor/vendor.txt, which image scanners otherwise
# report as a vulnerable setuptools installation (CVE-2025-47273) even though
# the vulnerable setuptools package_index module is not present.
RUN rm -rf /opt/venv/lib/python3.11/site-packages/pip \
           /opt/venv/lib/python3.11/site-packages/pip-*.dist-info \
           /opt/venv/bin/pip /opt/venv/bin/pip3 /opt/venv/bin/pip3.11

COPY --chown=finsight:finsight . .

USER 10001:10001

EXPOSE 5000 5050

# Readiness (not liveness): /readyz verifies the configured database answers
# SELECT 1 and returns 503 when unavailable, so Docker reports unhealthy when
# the DB-dependent service cannot persist state.
HEALTHCHECK --interval=15s --timeout=8s --start-period=45s --retries=4 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/readyz', timeout=5)"]

ENTRYPOINT ["python", "main.py"]
CMD ["monitor"]
