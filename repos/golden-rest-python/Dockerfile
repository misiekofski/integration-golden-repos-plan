# Multi-stage, non-root. Doc 01 section 1.
#
# The runtime image is the Azure Functions Python base (decision D2), which owns
# the HTTP server and invokes function_app.py. The build stage is a plain Python
# image so uv can resolve and install without polluting the runtime with a
# toolchain -- the thing you do not want in an image a scanner has to clear.

# --------------------------------------------------------------- build stage
FROM python:3.12-slim AS build

COPY --from=ghcr.io/astral-sh/uv:0.5 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /build

# Manifests first: this layer is cached until a dependency actually changes, which
# is the difference between a 10-second and a 3-minute rebuild on every commit.
COPY pyproject.toml uv.lock* ./
COPY packages/integration-platform/pyproject.toml packages/integration-platform/
COPY repos/golden-rest-python/pyproject.toml repos/golden-rest-python/

RUN uv sync --frozen --no-dev --no-install-project --package golden-rest-python --extra azure \
    || uv sync --no-dev --no-install-project --package golden-rest-python --extra azure

COPY packages/integration-platform/ packages/integration-platform/
COPY repos/golden-rest-python/ repos/golden-rest-python/

RUN uv sync --no-dev --package golden-rest-python --extra azure

# ------------------------------------------------------------- runtime stage
FROM mcr.microsoft.com/azure-functions/python:4-python3.12 AS runtime

ENV AzureWebJobsScriptRoot=/home/site/wwwroot \
    AzureFunctionsJobHost__Logging__Console__IsEnabled=true \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/home/site/wwwroot/.venv/bin:$PATH"

WORKDIR /home/site/wwwroot

COPY --from=build /build/.venv ./.venv
COPY repos/golden-rest-python/function_app.py repos/golden-rest-python/host.json ./
COPY repos/golden-rest-python/contracts/ ./contracts/

# Security patches for the base image. Microsoft rebuilds it, but not on our schedule,
# and Trivy (gate 9) fails on any HIGH or CRITICAL that already has a fix.
RUN apt-get update \
    && apt-get -y upgrade \
    && rm -rf /var/lib/apt/lists/* \
    && /opt/python/3/bin/python3 -m pip install --no-cache-dir --upgrade "setuptools>=78.1.1" \
    && (find / \( -path /proc -o -path /sys \) -prune -o \( -iname '*sbom*' -o -iname '*.spdx*' -o -iname '*.cdx*' -o -iname '*bom.json' \) -print || true) \
    && (grep -rlsF '70.3.0' / --exclude-dir=proc --exclude-dir=sys --exclude-dir=usr --exclude-dir=azure-functions-host --exclude-dir=FuncExtensionBundles | head -20 || true)

# The Functions base image ships a non-root `app` user; the host drops to it. The
# tree is read-only to that user on purpose: nothing this service does should
# write to its own image.
USER app

