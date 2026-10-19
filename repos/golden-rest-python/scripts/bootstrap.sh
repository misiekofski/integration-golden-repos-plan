#!/usr/bin/env bash
#
# Get a working development environment on macOS or Linux, from a clean clone.
#
# The Windows equivalent is bootstrap.ps1 and it is the one that matters most --
# the team is on Windows 11. This exists for CI runners and for the minority on a
# Mac, and the two are kept deliberately similar so that a problem reported by one
# can be reproduced by the other.
#
#   ./scripts/bootstrap.sh              full setup
#   ./scripts/bootstrap.sh --no-docker  skip the local stack

set -euo pipefail

SKIP_DOCKER=0
[[ "${1:-}" == "--no-docker" ]] && SKIP_DOCKER=1

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MONOREPO_ROOT="$(cd "${REPO_ROOT}/../.." && pwd)"

cyan() { printf '\n==> %s\n' "$1"; }
ok() { printf '    OK  %s\n' "$1"; }
warn() { printf '    --  %s\n' "$1"; }

have() { command -v "$1" >/dev/null 2>&1; }

printf '\nOrders API -- development bootstrap\n'
printf -- '-----------------------------------\n'

# --------------------------------------------------------------- prerequisites

cyan 'Checking prerequisites'

if ! have uv; then
  cat <<'MSG'
    uv is not installed. It manages Python and the virtualenv, and it is the only
    hard requirement -- it fetches Python 3.12 itself, so no system Python needed.

        curl -LsSf https://astral.sh/uv/install.sh | sh

    Then re-run this script in a new shell.
MSG
  exit 1
fi
ok "uv $(uv --version | sed 's/uv //')"

DOCKER_AVAILABLE=0
if [[ "${SKIP_DOCKER}" -eq 0 ]]; then
  if have docker && docker info >/dev/null 2>&1; then
    DOCKER_AVAILABLE=1
    ok 'Docker is running'
  else
    warn 'Docker not available. Continuing without it; use `make dev-nodb`.'
  fi
else
  warn 'Skipping Docker by request.'
fi

for tool in func:'run the Functions host locally' terraform:'plan the infrastructure' \
  az:'sign in to Azure' k6:'run the load test' node:'run spectral'; do
  name="${tool%%:*}"
  why="${tool#*:}"
  if have "${name}"; then ok "${name} (optional)"; else warn "${name} not found -- needed to ${why}"; fi
done

# ------------------------------------------------------------------ dependencies

cyan 'Installing dependencies'
(cd "${MONOREPO_ROOT}" && uv sync --all-packages --all-extras --all-groups)
ok 'Virtualenv ready at .venv'

# ------------------------------------------------------------------------ .env

cyan 'Configuring the environment'
if [[ -f "${REPO_ROOT}/.env" ]]; then
  ok '.env already exists -- leaving it alone'
else
  cp "${REPO_ROOT}/.env.example" "${REPO_ROOT}/.env"
  ok 'Created .env from .env.example'
  warn '.env is gitignored. Never commit it; gitleaks will fail the build.'
fi

if [[ ! -f "${REPO_ROOT}/local.settings.json" ]]; then
  cp "${REPO_ROOT}/local.settings.json.example" "${REPO_ROOT}/local.settings.json"
  ok 'Created local.settings.json for the Functions host'
fi

# ----------------------------------------------------------------- local stack

if [[ "${DOCKER_AVAILABLE}" -eq 1 ]]; then
  cyan 'Starting the local stack (Postgres, Azurite, JWT issuer, OTel Collector)'
  (cd "${REPO_ROOT}" && docker compose up -d --wait)
  ok 'Local stack is up'
fi

# -------------------------------------------------------------- prove it works

cyan 'Verifying'
(cd "${MONOREPO_ROOT}" && uv run --no-sync pytest -m 'not integration and not contract' -q)
ok 'Unit tests pass'

(cd "${REPO_ROOT}" && uv run --no-sync python scripts/export_openapi.py --check)
ok 'contracts/openapi.yaml is current'

if [[ "${DOCKER_AVAILABLE}" -eq 1 ]]; then
  if curl -fsS -X POST localhost:8080/token -d 'scope=Orders.Read' >/dev/null; then
    ok 'The local JWT issuer minted a token'
  else
    warn 'Could not reach the JWT issuer on :8080'
  fi
fi

# --------------------------------------------------------------------- next

printf '\nReady.\n\n'
printf '  Run the API:\n'
if [[ "${DOCKER_AVAILABLE}" -eq 1 ]]; then
  printf '      make dev                      # http://localhost:8000/docs\n\n'
  printf '  Call it:\n'
  printf '      TOKEN=$(make token)\n'
  printf '      curl -H "Authorization: Bearer $TOKEN" localhost:8000/v1/customers\n'
else
  printf '      make dev-nodb                 # no database, no auth, no Docker\n\n'
  printf '  Call it:\n'
  printf '      curl localhost:8000/v1/customers\n'
fi
printf '\n  Before you push:\n'
printf '      make check                    # the same gates CI runs\n\n'
