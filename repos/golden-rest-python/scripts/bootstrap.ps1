<#
.SYNOPSIS
    Get a working development environment on Windows, from a clean clone.

.DESCRIPTION
    Doc 01 §1: "scripts/bootstrap.ps1 is not optional. The audience is on Windows 11.
    A repo whose quickstart only works on macOS burns the first 45 minutes of every
    lab."

    This script checks what is installed, says plainly what is missing and how to get
    it, installs dependencies, starts the local stack if Docker is available, and
    verifies the result by actually calling the API.

    It is deliberately chatty about *why* each step matters. A participant who has to
    debug it on day one should be able to follow along.

.PARAMETER SkipDocker
    Set up for `make dev-nodb`: no database, no local issuer, no Docker. The escape
    hatch for a laptop where Docker Desktop will not start.

.EXAMPLE
    .\scripts\bootstrap.ps1
    .\scripts\bootstrap.ps1 -SkipDocker
#>
[CmdletBinding()]
param(
    [switch] $SkipDocker
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot '..')
$MonorepoRoot = Resolve-Path (Join-Path $RepoRoot '..' '..')

function Write-Step { param([string] $Message) Write-Host "`n==> $Message" -ForegroundColor Cyan }
function Write-Ok { param([string] $Message) Write-Host "    OK  $Message" -ForegroundColor Green }
function Write-Warn { param([string] $Message) Write-Host "    --  $Message" -ForegroundColor Yellow }

function Test-Command {
    param([string] $Name)
    $null -ne (Get-Command $Name -ErrorAction SilentlyContinue)
}

Write-Host ''
Write-Host 'Orders API -- development bootstrap' -ForegroundColor White
Write-Host '-----------------------------------' -ForegroundColor White

# --------------------------------------------------------------- prerequisites

Write-Step 'Checking prerequisites'

if (-not (Test-Command 'uv')) {
    Write-Host @'
    uv is not installed. It manages Python and the virtualenv, and it is the only
    hard requirement -- it will fetch Python 3.12 itself, so you do not need a
    system Python.

    Install it:

        winget install --id=astral-sh.uv -e

    or:

        irm https://astral.sh/uv/install.ps1 | iex

    Then re-run this script in a NEW terminal, so PATH is picked up.
'@ -ForegroundColor Red
    exit 1
}
Write-Ok "uv $((& uv --version) -replace 'uv ', '')"

$dockerAvailable = $false
if (-not $SkipDocker) {
    if (Test-Command 'docker') {
        try {
            & docker info 2>&1 | Out-Null
            if ($LASTEXITCODE -eq 0) {
                $dockerAvailable = $true
                Write-Ok 'Docker is running'
            }
            else {
                Write-Warn 'Docker is installed but not running. Start Docker Desktop, or re-run with -SkipDocker.'
            }
        }
        catch {
            Write-Warn 'Docker is installed but not responding. Re-run with -SkipDocker to continue without it.'
        }
    }
    else {
        Write-Warn 'Docker not found. You can still work: re-run with -SkipDocker, or use `.\make.ps1 dev-nodb`.'
    }
}
else {
    Write-Warn 'Skipping Docker by request. Postgres, the JWT issuer and the Collector will not run.'
}

foreach ($optional in @(
    @{ Name = 'func'; Why = 'run the Azure Functions host locally'; How = 'npm i -g azure-functions-core-tools@4 --unsafe-perm true' },
    @{ Name = 'terraform'; Why = 'plan and apply the infrastructure'; How = 'winget install --id=Hashicorp.Terraform -e' },
    @{ Name = 'az'; Why = 'sign in to Azure for deploys'; How = 'winget install --id=Microsoft.AzureCLI -e' },
    @{ Name = 'k6'; Why = 'run the load test'; How = 'winget install --id=k6.k6 -e' },
    @{ Name = 'node'; Why = 'run spectral against the contract'; How = 'winget install --id=OpenJS.NodeJS.LTS -e' }
)) {
    if (Test-Command $optional.Name) { Write-Ok "$($optional.Name) (optional)" }
    else { Write-Warn "$($optional.Name) not found -- needed to $($optional.Why). Install: $($optional.How)" }
}

# ------------------------------------------------------------------ dependencies

Write-Step 'Installing dependencies'
Push-Location $MonorepoRoot
try {
    & uv sync --all-packages --all-extras --all-groups
    if ($LASTEXITCODE -ne 0) { throw 'uv sync failed' }
    Write-Ok 'Virtualenv ready at .venv'
}
finally { Pop-Location }

# ------------------------------------------------------------------------ .env

Write-Step 'Configuring the environment'
$envFile = Join-Path $RepoRoot '.env'
if (Test-Path $envFile) {
    Write-Ok '.env already exists -- leaving it alone'
}
else {
    Copy-Item (Join-Path $RepoRoot '.env.example') $envFile
    Write-Ok 'Created .env from .env.example'
    # .env is gitignored and gitleaks fails the build if a secret reaches a commit.
    # Saying so here is cheaper than explaining it after someone commits one.
    Write-Warn '.env is gitignored. Never commit it; gitleaks will fail the build.'
}

$localSettings = Join-Path $RepoRoot 'local.settings.json'
if (-not (Test-Path $localSettings)) {
    Copy-Item (Join-Path $RepoRoot 'local.settings.json.example') $localSettings
    Write-Ok 'Created local.settings.json for the Functions host'
}

# ----------------------------------------------------------------- local stack

if ($dockerAvailable) {
    Write-Step 'Starting the local stack (Postgres, Azurite, JWT issuer, OTel Collector)'
    Push-Location $RepoRoot
    try {
        & docker compose up -d --wait
        if ($LASTEXITCODE -ne 0) { throw 'docker compose up failed' }
        Write-Ok 'Local stack is up'
    }
    finally { Pop-Location }
}

# -------------------------------------------------------------- prove it works

Write-Step 'Verifying'

Push-Location $MonorepoRoot
try {
    & uv run --no-sync pytest -m 'not integration and not contract' -q
    if ($LASTEXITCODE -ne 0) { throw 'The unit tests failed on a clean checkout. That is a bug in the repo, not in your machine -- please raise it.' }
    Write-Ok 'Unit tests pass'

    Push-Location $RepoRoot
    try {
        & uv run --no-sync python scripts/export_openapi.py --check
        if ($LASTEXITCODE -ne 0) { throw 'The committed contract is stale.' }
        Write-Ok 'contracts/openapi.yaml is current'
    }
    finally { Pop-Location }
}
finally { Pop-Location }

if ($dockerAvailable) {
    try {
        $token = (Invoke-RestMethod -Method Post -Uri 'http://localhost:8080/token' `
                -Body @{ scope = 'Orders.Read Orders.Write' }).access_token
        if ($token) { Write-Ok 'The local JWT issuer minted a token' }
    }
    catch {
        Write-Warn "Could not reach the JWT issuer: $($_.Exception.Message)"
    }
}

# --------------------------------------------------------------------- next

Write-Host ''
Write-Host 'Ready.' -ForegroundColor Green
Write-Host ''
Write-Host '  Run the API:' -ForegroundColor White
if ($dockerAvailable) {
    Write-Host '      .\make.ps1 dev                 # http://localhost:8000/docs'
    Write-Host ''
    Write-Host '  Call it:' -ForegroundColor White
    Write-Host '      $t = .\make.ps1 token'
    Write-Host '      curl -H "Authorization: Bearer $t" http://localhost:8000/v1/customers'
}
else {
    Write-Host '      .\make.ps1 dev-nodb            # no database, no auth, no Docker'
    Write-Host ''
    Write-Host '  Call it:' -ForegroundColor White
    Write-Host '      curl http://localhost:8000/v1/customers'
}
Write-Host ''
Write-Host '  Before you push:' -ForegroundColor White
Write-Host '      .\make.ps1 check               # the same gates CI runs'
Write-Host ''
