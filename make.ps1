<#
.SYNOPSIS
    The Makefile, for Windows. Same target names, same behaviour.

.DESCRIPTION
    The audience is on Windows 11 and `make` is not installed there. Doc 01 is
    explicit that a quickstart which only works on macOS burns the first 45 minutes
    of every lab, so every Makefile target has an exact equivalent here.

    The two are kept in step by `scripts/check_task_parity.py`, which runs in CI and
    fails if a target exists in one and not the other. Without that check this file
    rots within a month, and the people it exists for are the ones who find out.

.EXAMPLE
    .\make.ps1 help
    .\make.ps1 dev
    .\make.ps1 check
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [string] $Target = 'help'
)

$ErrorActionPreference = 'Stop'

$Rest = 'repos/golden-rest-python'
$Root = $PSScriptRoot

function Invoke-Uv {
    param([Parameter(ValueFromRemainingArguments)] [string[]] $Arguments)
    & uv run --no-sync @Arguments
    if ($LASTEXITCODE -ne 0) { throw "uv run $($Arguments -join ' ') failed with $LASTEXITCODE" }
}

function Invoke-InRest {
    param([Parameter(ValueFromRemainingArguments)] [string[]] $Arguments)
    Push-Location (Join-Path $Root $Rest)
    try { Invoke-Uv @Arguments }
    finally { Pop-Location }
}

switch ($Target) {

    'help' {
        Write-Host ''
        Write-Host '  Targets (identical to the Makefile):' -ForegroundColor Cyan
        Write-Host ''
        @(
            @('install',          'Create the virtualenv and install everything'),
            @('up',               'Start Postgres, Azurite, the JWT issuer and the OTel Collector'),
            @('down',             'Stop the local stack, keeping volumes'),
            @('clean',            'Stop the local stack and delete its data'),
            @('dev',              'Run the API with reload, against the local stack'),
            @('dev-nodb',         'Run the API with no database and no auth -- Docker not required'),
            @('token',            'Mint a local dev token (needs up)'),
            @('lint',             'ruff check + format check'),
            @('format',           'Fix what ruff can fix'),
            @('types',            'mypy --strict'),
            @('test',             'Unit tests (fast; no Docker)'),
            @('test-integration', 'Integration tests (needs Docker)'),
            @('test-contract',    'Schemathesis against the committed contract'),
            @('contract',         'Regenerate the contract and the schema'),
            @('contract-check',   'Fail if the committed contract or schema is stale'),
            @('spectral',         'Lint the contract against the shared DBB ruleset'),
            @('secrets',          'Scan for committed secrets'),
            @('check',            'Everything CI checks, in CI order'),
            @('load',             'Run the k6 load test against a deployed environment'),
            @('plan',             'terraform plan for the REST service')
        ) | ForEach-Object { '    {0,-18} {1}' -f $_[0], $_[1] | Write-Host }
        Write-Host ''
    }

    'install' { & uv sync --all-packages --all-extras --all-groups }

    'up'    { & docker compose -f "$Rest/compose.yaml" up -d --wait }
    'down'  { & docker compose -f "$Rest/compose.yaml" down }
    'clean' {
        & docker compose -f "$Rest/compose.yaml" down -v
        '.mypy_cache', '.pytest_cache', '.ruff_cache' | ForEach-Object {
            if (Test-Path $_) { Remove-Item -Recurse -Force $_ }
        }
    }

    'dev' {
        Invoke-InRest uvicorn orders_api.main:create_app --factory --reload --port 8000
    }

    'dev-nodb' {
        # Empty DATABASE_URL selects the in-memory repositories, so this works with
        # no Docker at all -- the escape hatch for a participant whose Docker
        # Desktop is broken at 09:05 on day one.
        $env:DATABASE_URL = ''
        $env:AUTH_ENABLED = 'false'
        $env:LOG_JSON = 'false'
        Invoke-InRest uvicorn orders_api.main:create_app --factory --reload --port 8000
    }

    'token' {
        $response = Invoke-RestMethod -Method Post -Uri 'http://localhost:8080/token' `
            -Body @{ scope = 'Orders.Read Orders.Write' }
        Write-Output $response.access_token
    }

    'lint' {
        Invoke-Uv ruff check .
        Invoke-Uv ruff format --check .
    }

    'format' {
        Invoke-Uv ruff check . --fix
        Invoke-Uv ruff format .
    }

    'types' {
        Invoke-Uv mypy 'packages/integration-platform/src' "$Rest/src"
    }

    'test'             { Invoke-Uv pytest -m 'not integration and not contract' }
    'test-integration' { Invoke-Uv pytest -m integration }
    'test-contract'    { Invoke-Uv pytest -m contract }

    'contract' {
        Invoke-InRest python scripts/export_openapi.py
        Invoke-InRest python scripts/generate_schema.py
        Invoke-InRest python scripts/check_deprecations.py
    }

    'contract-check' {
        Invoke-InRest python scripts/export_openapi.py --check
        Invoke-InRest python scripts/generate_schema.py --check
        Invoke-InRest python scripts/check_deprecations.py
    }

    'spectral' {
        & npx --yes '@stoplight/spectral-cli' lint "$Rest/contracts/openapi.yaml" `
            --ruleset spectral/dbb.yaml --fail-severity error
    }

    'secrets' {
        & gitleaks detect --redact --no-banner --config .gitleaks.toml
    }

    'check' {
        & "$PSCommandPath" lint
        & "$PSCommandPath" types
        & "$PSCommandPath" test
        & "$PSCommandPath" contract-check
        Write-Host ''
        Write-Host 'All local gates passed. CI additionally runs: gitleaks, spectral,' -ForegroundColor Green
        Write-Host 'oasdiff, integration, contract, Trivy and terraform validate.' -ForegroundColor Green
    }

    'load' {
        if (-not $env:BASE_URL) { throw 'Set $env:BASE_URL to the deployed environment first.' }
        & k6 run "$Rest/load/orders.js" -e "BASE_URL=$($env:BASE_URL)" -e "TOKEN=$($env:TOKEN)"
    }

    'plan' {
        Push-Location (Join-Path $Root "$Rest/infra")
        try {
            & terraform init -backend=false
            & terraform validate
            & terraform plan
        }
        finally { Pop-Location }
    }

    'deploy' {
        Write-Host 'Deployment runs in CI via OIDC federation -- see .github/workflows/.'
        Write-Host 'For a personal environment: cd infra; terraform apply; then'
        Write-Host 'func azure functionapp publish (terraform output -raw function_app_name)'
        exit 1
    }

    default {
        Write-Error "Unknown target '$Target'. Run '.\make.ps1 help' for the list."
        exit 1
    }
}
