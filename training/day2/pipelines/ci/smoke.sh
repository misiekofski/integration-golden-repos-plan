#!/usr/bin/env bash
# Smoke test after a deploy: /api/_meta/version must report the commit we just deployed.
# Usage: smoke.sh <resource-group> <app-name> <host> <expected-sha> [--slot staging]
set -euo pipefail
rg="$1"; app="$2"; host="$3"; expected="$4"; shift 4

key=$(az functionapp keys list -g "$rg" -n "$app" "$@" --query functionKeys.default -o tsv)

for attempt in 1 2 3 4 5 6; do
  if body=$(curl -fsS --max-time 20 "https://$host/api/_meta/version?code=$key"); then
    sha=$(printf '%s' "$body" | python3 -c "import json,sys; print(json.load(sys.stdin)['git_sha'])")
    echo "attempt $attempt: $host runs $sha (expected $expected)"
    [ "$sha" = "$expected" ] && exit 0
  else
    echo "attempt $attempt: $host not answering yet"
  fi
  sleep 10
done

echo "##vso[task.logissue type=error]$host does not run $expected"
exit 1
