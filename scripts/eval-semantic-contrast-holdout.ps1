param(
    [string]$BinaryPath = 'out/tinygpt-v3-loss.exe',
    [string]$OutRoot = 'out/reasoning-expansion/semantic-contrast-v1/holdout-once'
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
function Resolve-Project([string]$Path) {
    if ([IO.Path]::IsPathRooted($Path)) { return [IO.Path]::GetFullPath($Path) }
    return [IO.Path]::GetFullPath((Join-Path $projectRoot $Path))
}
function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function ReadJson([string]$Path) { Get-Content -LiteralPath $Path -Raw -Encoding utf8 | ConvertFrom-Json }

$binary = Resolve-Project $BinaryPath
$out = Resolve-Project $OutRoot
$dataRoot = Resolve-Project 'data/reasoning-single-fact-semantic/v2'
$manifestPath = Join-Path $dataRoot 'manifest.json'
$manifest = ReadJson $manifestPath
$expectedManifest = '9802d0577d55b6c300320d7307f37d272a63f76daf61368f9aada00bb0142acb'
$expectedBinary = 'c7a13719102ad0cfffd3ee281bbe47bb78b23b5c69d0543cc16050d6fd578cd5'
if ((Digest $manifestPath) -ne $expectedManifest) { throw 'Frozen semantic data manifest changed.' }
if ((Digest $binary) -ne $expectedBinary) { throw 'Frozen training/evaluation executable changed.' }
if (Test-Path -LiteralPath $out) { throw "Preserving existing one-time evaluation: $out" }

$persona = Join-Path $dataRoot 'persona.json'
$jobs = @()
foreach ($task in @('size', 'information')) {
    $summaryPath = Resolve-Project "out/reasoning-expansion/semantic-contrast-v1/$task/$task-direct-s42/summary.json"
    $summary = ReadJson $summaryPath
    if ($summary.status -ne 'completed' -or $summary.configuration.task -ne $task -or $summary.configuration.answer_format -ne 'direct' -or $summary.sealed_test_opened) {
        throw "No valid preselected model for $task."
    }
    $init = Resolve-Project $summary.configuration.init
    $selected = Resolve-Project $summary.selected.model
    if ((Digest $init) -ne $summary.configuration.init_sha256 -or (Digest $selected) -ne $summary.selected.model_sha256) {
        throw "Checkpoint hash mismatch for $task."
    }
    $train = Resolve-Project $summary.configuration.data
    if ((Digest $train) -ne $summary.configuration.data_sha256) { throw "Training source hash mismatch for $task." }
    $holdoutRelative = "$task/holdout.direct.jsonl"
    $holdout = Join-Path $dataRoot ($holdoutRelative.Replace('/', [IO.Path]::DirectorySeparatorChar))
    $entry = $manifest.files.PSObject.Properties[$holdoutRelative].Value
    if ($null -eq $entry -or $entry.split -ne 'holdout' -or $entry.format -ne 'direct' -or (Digest $holdout) -ne $entry.sha256) {
        throw "Frozen holdout hash/split mismatch for $task."
    }
    if ($task -eq 'size' -and $entry.rows -ne 24) { throw 'Unexpected size holdout size.' }
    if ($task -eq 'information' -and $entry.rows -ne 640) { throw 'Unexpected information holdout size.' }
    foreach ($arm in @(@('warm-start', $init), @('selected', $selected))) {
        $label = $arm[0]
        $model = $arm[1]
        $report = Join-Path $out "$task-$label.json"
        $jobs += [pscustomobject]@{ task=$task; arm=$label; model=$model; model_sha256=(Digest $model); cases=$holdout; cases_sha256=$entry.sha256; rows=[int]$entry.rows; report=$report; training=$train; training_sha256=$summary.configuration.data_sha256 }
    }
}

[void][IO.Directory]::CreateDirectory($out)
$record = [ordered]@{
    status = 'running'
    purpose = 'one-time internal fold holdout assessment after checkpoint selection; no further tuning on this data'
    started_utc = [DateTime]::UtcNow.ToString('o')
    manifest = $manifestPath
    manifest_sha256 = Digest $manifestPath
    binary = $binary
    binary_sha256 = Digest $binary
    persona = $persona
    persona_sha256 = Digest $persona
    opened_holdout_splits = @('size/holdout.direct.jsonl', 'information/holdout.direct.jsonl')
    global_blind = $false
    no_further_tuning_on_holdout = $true
    jobs = @()
}
function Store-Record { $record | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath (Join-Path $out 'evaluation.json') -Encoding utf8 }
Store-Record
$oldLocation = Get-Location
try {
    Set-Location -LiteralPath $projectRoot
    foreach ($job in $jobs) {
        if ((Digest $manifestPath) -ne $record.manifest_sha256 -or (Digest $binary) -ne $record.binary_sha256 -or
            (Digest $persona) -ne $record.persona_sha256 -or (Digest $job.model) -ne $job.model_sha256 -or
            (Digest $job.cases) -ne $job.cases_sha256 -or (Digest $job.training) -ne $job.training_sha256) {
            throw 'Frozen evaluation input changed.'
        }
        & $binary eval-reasoning -model $job.model -cases $job.cases -training $job.training -persona $persona -tokens 16 -answer-format direct -out $job.report 2>&1 |
            Tee-Object -FilePath ($job.report + '.log')
        if ($LASTEXITCODE -ne 0) { throw "Evaluation failed: $($job.task)/$($job.arm)" }
        $raw = ReadJson $job.report
        if ($raw.results.Count -ne $job.rows -or $raw.answer_format -ne 'direct' -or $raw.random_baseline) { throw 'Incomplete or wrong-mode evaluation.' }
        $correct = 0
        $format = 0
        $stop = 0
        foreach ($result in $raw.results) {
            if ($result.correct) { $correct++ }
            if ($result.predicted -ne '' -and $result.error -eq '') { $format++ }
            if ($result.stop_reason -eq 'stop') { $stop++ }
        }
        $record.jobs += [pscustomobject]@{task=$job.task;arm=$job.arm;model=$job.model;model_sha256=$job.model_sha256;cases=$job.cases;cases_sha256=$job.cases_sha256;rows=$job.rows;correct=$correct;format=$format;normal_stop=$stop;report=$job.report;report_sha256=(Digest $job.report)}
        Store-Record
    }
    $record.status = 'completed'
    $record.finished_utc = [DateTime]::UtcNow.ToString('o')
    Store-Record
} catch {
    $record.status = 'failed'
    $record.error = $_.Exception.Message
    Store-Record
    throw
} finally {
    Set-Location -LiteralPath $oldLocation
}
Write-Output "Completed one-time evaluation. Results: $out"
