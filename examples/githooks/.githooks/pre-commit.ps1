$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true

Set-Location -LiteralPath (git rev-parse --show-toplevel)
devdull-python --pre-commit

$PSNativeCommandUseErrorActionPreference = $false
python -m pytest -m unit
$pytestExitCode = $LASTEXITCODE
$PSNativeCommandUseErrorActionPreference = $true
if ($pytestExitCode -notin @(0, 5)) {
  throw "Unit tests failed with exit code $pytestExitCode."
}
