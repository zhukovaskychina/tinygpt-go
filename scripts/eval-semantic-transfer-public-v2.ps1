param(
    [string]$BinaryPath = 'out/tinygpt-v3-loss.exe',
    [string]$OutRoot = 'out/reasoning-expansion/semantic-contrast-v1/public-multifact-transfer-once'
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
$semanticRoot = Resolve-Project 'data/reasoning-single-fact-semantic/v2'
$semanticManifestPath = Join-Path $semanticRoot 'manifest.json'
$semanticManifest = ReadJson $semanticManifestPath
$dataRoot = Resolve-Project 'data/reasoning-expansion/v2'
$dataManifestPath = Join-Path $dataRoot 'manifest.json'
$dataManifest = ReadJson $dataManifestPath
$persona = Join-Path $semanticRoot 'persona.json'
$expectedBinary = 'c7a13719102ad0cfffd3ee281bbe47bb78b23b5c69d0543cc16050d6fd578cd5'
if ((Digest $binary) -ne $expectedBinary) { throw 'Frozen evaluation executable changed.' }
if ((Digest $semanticManifestPath) -ne '9802d0577d55b6c300320d7307f37d272a63f76daf61368f9aada00bb0142acb') { throw 'Semantic course manifest changed.' }
if (Test-Path -LiteralPath $out) { throw "Preserving existing one-time public regression: $out" }

$jobs = @()
foreach ($task in @('size', 'information')) {
    $summaryPath = Resolve-Project "out/reasoning-expansion/semantic-contrast-v1/$task/$task-direct-s42/summary.json"
    $summary = ReadJson $summaryPath
    $warm = Resolve-Project $summary.configuration.init
    $selected = Resolve-Project $summary.selected.model
    if ((Digest $warm) -ne $summary.configuration.init_sha256 -or (Digest $selected) -ne $summary.selected.model_sha256) { throw "Semantic checkpoint hash mismatch: $task" }
    $caseRelative = "$task-test.direct.jsonl"
    $cases = Join-Path $dataRoot $caseRelative
    $caseEntry = $dataManifest.files.PSObject.Properties[$caseRelative].Value
    if ($null -eq $caseEntry -or $caseEntry.split -ne 'test' -or (Digest $cases) -ne $caseEntry.sha256) { throw "Public v2 case hash mismatch: $task" }
    $train = Resolve-Project "data/reasoning-expansion/v2/$task-train.direct.jsonl"
    if ((Digest $train) -ne $dataManifest.files.PSObject.Properties["$task-train.direct.jsonl"].Value.sha256) { throw "Public v2 training-hash mismatch: $task" }
    foreach ($arm in @(@('production-original', (Resolve-Project 'out/reasoning-4k.json')), @('warm-start', $warm), @('semantic-selected', $selected))) {
        $label = $arm[0]
        $model = $arm[1]
        $report = Join-Path $out "$task-$label.json"
        $jobs += [pscustomobject]@{task=$task;arm=$label;model=$model;model_sha256=(Digest $model);cases=$cases;cases_sha256=$caseEntry.sha256;rows=[int]$caseEntry.rows;training=$train;training_sha256=(Digest $train);report=$report}
    }
}

[void][IO.Directory]::CreateDirectory($out)
$record = [ordered]@{
    status = 'running'
    purpose = 'one-time public regression to assess transfer from semantic single-fact curriculum to previously opened multi-fact v2 questions'
    started_utc = [DateTime]::UtcNow.ToString('o')
    semantic_manifest_sha256 = Digest $semanticManifestPath
    public_multifact_manifest_sha256 = Digest $dataManifestPath
    binary = $binary
    binary_sha256 = Digest $binary
    persona = $persona
    persona_sha256 = Digest $persona
    opened_public_questions = $true
    no_further_tuning_on_these_questions = $true
    global_blind = $false
    jobs = @()
}
function Store-Record { $record | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath (Join-Path $out 'evaluation.json') -Encoding utf8 }
Store-Record
$oldLocation = Get-Location
try {
    Set-Location -LiteralPath $projectRoot
    foreach ($job in $jobs) {
        if ((Digest $binary) -ne $record.binary_sha256 -or (Digest $job.model) -ne $job.model_sha256 -or
            (Digest $job.cases) -ne $job.cases_sha256 -or (Digest $job.training) -ne $job.training_sha256 -or
            (Digest $persona) -ne $record.persona_sha256) { throw 'Frozen public regression input changed.' }
        & $binary eval-reasoning -model $job.model -cases $job.cases -training $job.training -persona $persona -tokens 16 -answer-format direct -out $job.report 2>&1 |
            Tee-Object -FilePath ($job.report + '.log')
        if ($LASTEXITCODE -ne 0) { throw "Evaluation failed: $($job.task)/$($job.arm)" }
        $raw = ReadJson $job.report
        if ($raw.results.Count -ne $job.rows -or $raw.answer_format -ne 'direct' -or $raw.random_baseline) { throw 'Incomplete or wrong-mode public regression.' }
        $correct = 0; $format = 0; $normalStop = 0
        foreach ($result in $raw.results) { if ($result.correct) { $correct++ }; if (-not $result.error) { $format++ }; if ($result.stop_reason -eq 'stop') { $normalStop++ } }
        $record.jobs += [pscustomobject]@{task=$job.task;arm=$job.arm;model=$job.model;model_sha256=$job.model_sha256;cases=$job.cases;cases_sha256=$job.cases_sha256;rows=$job.rows;correct=$correct;format=$format;normal_stop=$normalStop;report=$job.report;report_sha256=(Digest $job.report)}
        Store-Record
    }
    $record.status = 'completed'; $record.finished_utc = [DateTime]::UtcNow.ToString('o'); Store-Record
} catch {
    $record.status = 'failed'; $record.error = $_.Exception.Message; Store-Record; throw
} finally { Set-Location -LiteralPath $oldLocation }
Write-Output "Completed public regression. Results: $out"
