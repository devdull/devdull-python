$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true

Set-Location -LiteralPath (git rev-parse --show-toplevel)
devdull-python --pre-commit
