param(
    [Parameter(Mandatory)][string]$ReportsRoot,
    [string[]]$PythonVersions = @()
)

$ErrorActionPreference = 'Stop'

function Format-Cell([string]$Text) {
    $cell = ($Text -replace '\s+', ' ').Trim()
    if ($cell.Length -gt 400) {
        $cell = $cell.Substring(0, 400) + '…'
    }
    [System.Net.WebUtility]::HtmlEncode($cell).Replace('|', '&#124;').Replace('`', '&#96;').Replace('[', '&#91;').Replace(']', '&#93;')
}

$lines = [System.Collections.Generic.List[string]]::new()
$rows = [System.Collections.Generic.List[string]]::new()
$failures = [System.Collections.Generic.List[string]]::new()
$problems = [System.Collections.Generic.List[string]]::new()
$totals = @{ Passed = 0; Failed = 0; Errors = 0; Skipped = 0 }
$settings = [System.Xml.XmlReaderSettings]::new()
$settings.DtdProcessing = [System.Xml.DtdProcessing]::Prohibit

# The artifact downloader extracts a single match directly into its destination.
$flatVersion = $null
$flatManifest = Join-Path $ReportsRoot 'steps.json'
if (Test-Path -LiteralPath $flatManifest) {
    try {
        $flatVersion = (Get-Content -LiteralPath $flatManifest -Raw | ConvertFrom-Json).python
    }
    catch {
        $problems.Add('The downloaded test artifact has invalid activity metadata.')
    }
}

$lines.Add('## Test results')
$lines.Add('')
foreach ($version in $PythonVersions) {
    $directory = Join-Path $ReportsRoot "results-python-$version"
    if ($flatVersion -eq $version) {
        $directory = $ReportsRoot
    }
    if (-not (Test-Path -LiteralPath $directory -PathType Container)) {
        $problems.Add("Python $version did not upload a results artifact.")
        continue
    }
    try {
        $summaryPath = Join-Path $directory 'steps.json'
        $activity = Get-Content -LiteralPath $summaryPath -Raw | ConvertFrom-Json -AsHashtable
        foreach ($step in $activity.steps.GetEnumerator()) {
            if ($step.Value -ne 'success') {
                $problems.Add("Python $version — $($step.Key): $($step.Value)")
            }
        }
    }
    catch {
        $problems.Add("Python $version — activity metadata is missing or unreadable.")
    }

    foreach ($required in 'TEST-unit.xml', 'TEST-integration.xml') {
        if (-not (Test-Path -LiteralPath (Join-Path $directory $required))) {
            $problems.Add("Python $version — $required is missing.")
        }
    }

    foreach ($file in (Get-ChildItem -LiteralPath $directory -Filter 'TEST-*.xml' -File | Sort-Object Name)) {
        try {
            $reader = [System.Xml.XmlReader]::Create($file.FullName, $settings)
            try {
                $report = [System.Xml.XmlDocument]::new()
                $report.Load($reader)
            }
            finally {
                $reader.Dispose()
            }
            if ($report.DocumentElement.LocalName -notin 'testsuite', 'testsuites') {
                throw 'The report root must be testsuite or testsuites.'
            }
            $cases = $report.SelectNodes('//testcase')
            $failed = $report.SelectNodes('//testcase[failure]').Count
            $errors = $report.SelectNodes('//testcase[error]').Count
            $skipped = $report.SelectNodes('//testcase[skipped and not(failure or error)]').Count
            $passed = $report.SelectNodes('//testcase[not(failure or error or skipped)]').Count
            foreach ($suite in $report.SelectNodes('//testsuite | /testsuites')) {
                if ([int]$suite.GetAttribute('failures') -gt $suite.SelectNodes('.//testcase[failure]').Count -or
                    [int]$suite.GetAttribute('errors') -gt $suite.SelectNodes('.//testcase[error]').Count) {
                    $problems.Add("Python $version — $($file.Name) declares additional failures or errors.")
                    break
                }
            }
            foreach ($case in $report.SelectNodes('//testcase[failure or error]')) {
                $label = ($case.GetAttribute('classname'), $case.GetAttribute('name') | Where-Object { $_ }) -join ' / '
                $result = $case.SelectSingleNode('failure | error')
                $detail = $result.GetAttribute('message') ? $result.GetAttribute('message') : $result.InnerText
                $failures.Add("| $version | $(Format-Cell $file.Name) | $(Format-Cell $label) | $(Format-Cell $detail) |")
            }
            $totals.Passed += $passed
            $totals.Failed += $failed
            $totals.Errors += $errors
            $totals.Skipped += $skipped
            $rows.Add("| $version | $(Format-Cell $file.Name) | $($cases.Count) | $passed | $failed | $errors | $skipped |")
        }
        catch {
            $problems.Add("Python $version — $($file.Name) could not be read: $($_.Exception.Message)")
        }
    }
    if (-not (Get-ChildItem -LiteralPath $directory -Filter 'TEST-*.xml' -File)) {
        $problems.Add("Python $version did not produce any JUnit reports.")
    }
}

if (-not $PythonVersions) {
    $problems.Add('The workflow did not resolve the Python test matrix.')
}
$lines.Add("**$($totals.Passed) passed · $($totals.Failed) failed · $($totals.Errors) errors · $($totals.Skipped) skipped**")
$lines.Add('')
if ($problems.Count) {
    $lines.Add('### Missing results and failed activities')
    $lines.Add('')
    foreach ($problem in $problems) {
        $lines.Add("- $(Format-Cell $problem)")
    }
    $lines.Add('')
}
if ($failures.Count) {
    $lines.Add('### Failed test cases')
    $lines.Add('')
    $lines.Add('| Python | Report | Test case | Message |')
    $lines.Add('| --- | --- | --- | --- |')
    foreach ($failure in ($failures | Select-Object -First 100)) {
        $lines.Add($failure)
    }
    if ($failures.Count -gt 100) {
        $lines.Add('')
        $lines.Add('Showing the first 100 failed cases. The per-version JUnit artifacts contain the full results.')
    }
    $lines.Add('')
}
if ($rows.Count) {
    $lines.Add('### Reports by Python version')
    $lines.Add('')
    $lines.Add('| Python | Report | Cases | Passed | Failed | Errors | Skipped |')
    $lines.Add('| --- | --- | ---: | ---: | ---: | ---: | ---: |')
    $lines.AddRange($rows)
}
Add-Content -LiteralPath $env:GITHUB_STEP_SUMMARY -Value $lines.ToArray() -Encoding utf8
if ($problems.Count -or $totals.Failed -or $totals.Errors) {
    throw 'Test results contain failures, errors, or missing reports. See the run summary.'
}
