param()
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root

function Get-Sha256([string]$Path) {
    (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

$checkpoint = 'out/reasoning-expansion/v4-all-kinds-2000-step-v1/step002000.json'
$training = 'data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl'
$persona = 'data/persona/rabbit.json'
$run = 'out/reasoning-expansion/v4-answer-state-probe-step2000/surface-controls'
$expectedCheckpoint = 'bf9cc3bc323a2a45ef1746a62f32d3b38b57376e0febbba88513d1ec52b756d6'
$goExecutable = Join-Path $env:USERPROFILE 'go/go1.27.2/bin/go.exe'
$goVersion = (& $goExecutable version).Trim()

if (Test-Path -LiteralPath $run) { throw "Preserve existing output; choose a fresh run id: $run" }
if ((Get-Sha256 $checkpoint) -ne $expectedCheckpoint) { throw 'Pinned step-2000 checkpoint changed.' }
$cases = @(
    @{ name = 'size-renamed'; path = 'data/reasoning-expansion/v4-all-kinds-v2/size-test-renamed.proof.jsonl'; task = 'size' },
    @{ name = 'size-reordered'; path = 'data/reasoning-expansion/v4-all-kinds-v2/size-test-reordered.proof.jsonl'; task = 'size' },
    @{ name = 'information-renamed'; path = 'data/reasoning-expansion/v4-all-kinds-v2/information-test-renamed.proof.jsonl'; task = 'information' },
    @{ name = 'information-reordered'; path = 'data/reasoning-expansion/v4-all-kinds-v2/information-test-reordered.proof.jsonl'; task = 'information' }
)
$caseHashes = @{}
foreach ($case in $cases) { $caseHashes[$case.name] = Get-Sha256 $case.path }
New-Item -ItemType Directory -Path $run | Out-Null
$contract = [ordered]@{
    created_utc = [DateTime]::UtcNow.ToString('o')
    purpose = 'One-checkpoint diagnostic surface controls; no training and no test-based selection.'
    checkpoint = $checkpoint
    checkpoint_sha256 = Get-Sha256 $checkpoint
    evaluation_command = 'run.ps1 -> go run . eval-reasoning'
    go_sdk = $goExecutable
    go_version = $goVersion
    training_for_majority_baseline = $training
    training_sha256 = Get-Sha256 $training
    persona = $persona
    persona_sha256 = Get-Sha256 $persona
    case_files_sha256 = $caseHashes
    decoding = 'proof; deterministic greedy; 64 generated-token limit; strict answer-field scorer'
    comparisons = @(
        'original versus renamed: same parent scenes, query, and labels; entity and location symbols consistently relabeled',
        'original versus reordered: same parent scenes, query, and labels; fact sentence order changed'
    )
    test_previously_opened = $true
    deployment = $false
}
$contract | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath (Join-Path $run 'contract.json') -Encoding utf8

foreach ($case in $cases) {
    $output = Join-Path $run ($case.name + '.raw.json')
    $log = Join-Path $run ($case.name + '.eval.log')
    $arguments = [string[]]@(
        'eval-reasoning', '-model', $checkpoint, '-cases', $case.path,
        '-training', $training, '-persona', $persona, '-answer-format', 'proof',
        '-tokens', '64', '-out', $output
    )
    & .\run.ps1 @arguments *> $log
    if ($LASTEXITCODE -ne 0) { throw "Evaluation failed for $($case.name); preserve $log" }
}

$results = @{}
foreach ($case in $cases) {
    $path = Join-Path $run ($case.name + '.raw.json')
    $raw = Get-Content -LiteralPath $path -Raw | ConvertFrom-Json
    $correct = 0
    $format = 0
    $total = 0
    foreach ($score in $raw.scores.PSObject.Properties.Value) {
        $correct += [int]$score.correct
        $format += [int]$score.format
        $total += [int]$score.total
    }
    $predicted = @{}
    $stops = @{}
    foreach ($row in $raw.results) {
        $label = if ($row.predicted) { $row.predicted } else { '<invalid>' }
        if (-not $predicted.ContainsKey($label)) { $predicted[$label] = 0 }
        $predicted[$label]++
        if (-not $stops.ContainsKey($row.stop_reason)) { $stops[$row.stop_reason] = 0 }
        $stops[$row.stop_reason]++
    }
    $results[$case.name] = [ordered]@{
        path = $path
        sha256 = Get-Sha256 $path
        score = $raw.scores
        confusion = $raw.confusion
        predicted_answers = $predicted
        complete_scene_groups = $raw.scene_consistency
        proof_depth_scores = $raw.proof_depth_scores
        format = @{ correct = $format; total = $total }
        accuracy = @{ correct = $correct; total = $total }
        stop_reasons = $stops
    }
}
$report = [ordered]@{
    schema = 'v4-fixed-checkpoint-surface-control-results-v1'
    contract_sha256 = Get-Sha256 (Join-Path $run 'contract.json')
    results = $results
    limitations = @(
        'The v4 diagnostic test was previously opened; these are not blind results.',
        'Renaming/reordering effects can diagnose surface sensitivity but cannot prove reasoning.',
        'No model weights, optimizer state, training data, service, or deployed checkpoint were changed.'
    )
}
$report | ConvertTo-Json -Depth 15 | Set-Content -LiteralPath (Join-Path $run 'summary.json') -Encoding utf8
Write-Output (Get-Content -LiteralPath (Join-Path $run 'summary.json') -Raw)
