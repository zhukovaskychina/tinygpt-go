$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    $candidates = @(
        @{ model='out/reasoning-batch-stage2.json'; report='out/reasoning-batch-stage2-dev.json' },
        @{ model='out/reasoning-batch-stage3-step000500.json'; report='out/reasoning-batch-stage3-step000500-dev.json' },
        @{ model='out/reasoning-batch-stage3.json'; report='out/reasoning-batch-stage3-dev.json' }
    )
    $best = $null
    foreach ($candidate in $candidates) {
        $report = Get-Content -Raw -LiteralPath $candidate.report | ConvertFrom-Json
        $scores = @($report.scores.PSObject.Properties.Value)
        if ($scores.Count -ne 12 -or @($scores | Where-Object { $_.total -ne 50 }).Count -ne 0) {
            throw "Expected all 12 development groups with 50 cases: $($candidate.report)"
        }
        $digest = (Get-FileHash -LiteralPath $candidate.model -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($report.sha256.PSObject.Properties[$candidate.model].Value -ne $digest) { throw 'Model changed after evaluation' }
        $devDigest = (Get-FileHash -LiteralPath data/reasoning/dev.jsonl -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($report.sha256.PSObject.Properties['data/reasoning/dev.jsonl'].Value -ne $devDigest) { throw 'Development set changed' }
        $correct = ($scores | Measure-Object -Property correct -Sum).Sum
        $format = ($scores | Measure-Object -Property format -Sum).Sum
        $entry = @{ model=$candidate.model; report=$candidate.report; correct=$correct; total=600; format=$format; sha256=$digest }
        if ($null -eq $best -or $entry.correct -gt $best.correct -or ($entry.correct -eq $best.correct -and $entry.format -gt $best.format)) { $best = $entry }
    }
    Copy-Item -LiteralPath $best.model -Destination out/reasoning-4k.json
    $best.criterion = 'Development macro accuracy over 12 equally sized groups; format tie-break; earliest candidate on exact tie. No test scores used.'
    $best | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath out/reasoning-selection.json -Encoding utf8
    Write-Output "Selected $($best.model): $($best.correct)/600; this does not imply every task meets its target."
}
finally { Pop-Location }
