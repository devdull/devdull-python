$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true

$repository = git rev-parse --show-toplevel
Set-Location -LiteralPath $repository

$python = uv python find --system
$env:UV_PROJECT_ENVIRONMENT = Join-Path $repository '.venv'

uv sync `
  --python $python `
  --all-packages `
  --all-groups

$activateScript = @(
  (Join-Path $repository '.venv/Scripts/Activate.ps1'),
  (Join-Path $repository '.venv/bin/Activate.ps1')
) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1

if (-not $activateScript) {
  Write-Error 'Unable to find the .venv activation script.'
}

. $activateScript
uv run --active --no-sync devdull-python --pre-commit

$PSNativeCommandUseErrorActionPreference = $false
uv run --active --no-sync python -m pytest -m unit
$pytestExitCode = $LASTEXITCODE
$PSNativeCommandUseErrorActionPreference = $true
if ($pytestExitCode -notin @(0, 5)) {
  throw "Unit tests failed with exit code $pytestExitCode."
}
