$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true

$repository = gh repo view --json nameWithOwner --jq .nameWithOwner
if ($LASTEXITCODE -ne 0) {
  throw 'Unable to resolve the current GitHub repository.'
}

$rulesetPath = Join-Path $PSScriptRoot '../rulesets/main.json'
$rulesetName = (Get-Content -LiteralPath $rulesetPath -Raw | ConvertFrom-Json).name
$existing = gh api "repos/$repository/rulesets" --jq ".[] | select(.name == `"$rulesetName`") | .id"
if ($LASTEXITCODE -ne 0) {
  throw 'Unable to inspect repository rulesets.'
}

if ($existing) {
  gh api --method PUT "repos/$repository/rulesets/$existing" --input $rulesetPath
} else {
  gh api --method POST "repos/$repository/rulesets" --input $rulesetPath
}
if ($LASTEXITCODE -ne 0) {
  throw 'Unable to apply the main branch ruleset.'
}

gh api --method PATCH "repos/$repository" `
  -F allow_auto_merge=true `
  -F allow_squash_merge=true `
  -F allow_merge_commit=false `
  -F allow_rebase_merge=false `
  -F delete_branch_on_merge=true
if ($LASTEXITCODE -ne 0) {
  throw 'Unable to apply repository merge settings.'
}

Write-Output "Configured GitHub repository $repository."
