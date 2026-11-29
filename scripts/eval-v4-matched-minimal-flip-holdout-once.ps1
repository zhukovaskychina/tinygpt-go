param()
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function SaveJson($Value, [string]$Path) { $Value | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $Path -Encoding utf8 }
$package = 'data/reasoning-expansion/v4-matched-minimal-flips-v2'
$trainOut = 'out/reasoning-expansion/v4-matched-minimal-flips-training-v3'
$out = 'out/reasoning-expansion/v4-matched-minimal-flips-holdout-once-v1'
$binary = 'out/reasoning-expansion/v4-counterfactual-triplets-v1/tinygpt.exe'
$persona = 'data/persona/rabbit.json'
$warm = 'out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json'
$control = 'out/reasoning-expansion/v4-matched-minimal-flips-training-v2/control-step500.json'
$treatment = "$trainOut/treatment-step500.json"
foreach ($p in @("$package/audit.json","$package/manifest.json","$package/holdout.proof.jsonl",$binary,$persona,$warm,$control,$treatment)) {
    if (-not (Test-Path -LiteralPath $p)) { throw "Missing frozen input: $p" }
}
if (Test-Path -LiteralPath $out) { throw "One-time holdout already exists; preserving: $out" }
[void][IO.Directory]::CreateDirectory($out)
$models = [ordered]@{'warm-start'=$warm;'control'=$control;'treatment'=$treatment}
$record = [ordered]@{
    schema = 'v4-matched-minimal-flip-holdout-once-v1'; status = 'running'
    question = 'Does replacing 384 original rows with exact-query minimal fact-flip triplets improve new-entity three-way factual consistency?'
    holdout_opened = $true; no_tuning_after_holdout = $true; global_blind = $false
    source_manifest_sha256 = Digest "$package/manifest.json"; audit_sha256 = Digest "$package/audit.json"
    evaluation_binary_sha256 = Digest $binary; persona_sha256 = Digest $persona; cases_sha256 = Digest "$package/holdout.proof.jsonl"
    model_hashes = @{}; reports = @()
    decode = 'strict proof, deterministic greedy, 64-token cap; exact answer label; normal stop tracked'
    note = 'New entity-name holdout separated from current treatment examples; global exclusion from all historical checkpoint provenance is not proven.'
}
foreach ($arm in $models.Keys) { $record.model_hashes[$arm] = Digest $models[$arm] }
SaveJson $record "$out/contract.json"
foreach ($arm in $models.Keys) {
    $train = if ($arm -eq 'treatment') { "$package/treatment-train.proof.jsonl" } else { "$package/control-train.proof.jsonl" }
    foreach ($task in @('size','information')) {
        $all = Get-Content -LiteralPath "$package/holdout.proof.jsonl" -Encoding utf8 | ForEach-Object { $_ | ConvertFrom-Json }
        $cases = @($all | Where-Object { $_.category -eq $task })
        $caseFile = "$out/holdout-$task.proof.jsonl"
        $cases | ForEach-Object { $_ | ConvertTo-Json -Compress -Depth 20 } | Set-Content -LiteralPath $caseFile -Encoding utf8
        $report = "$out/$arm-$task.raw.json"
        & $binary eval-reasoning -model $models[$arm] -cases $caseFile -training $train -persona $persona -answer-format proof -tokens 64 -out $report *> "$report.log"
        if ($LASTEXITCODE -ne 0) { $record.status='failed'; SaveJson $record "$out/contract.json"; throw "Holdout evaluation failed: $arm/$task" }
        $raw = Get-Content -LiteralPath $report -Raw -Encoding utf8 | ConvertFrom-Json
        if ($raw.results.Count -ne 48 -or $raw.answer_format -ne 'proof') { throw "Incomplete holdout: $arm/$task" }
        $correct = @($raw.results | Where-Object correct).Count
        $format = @($raw.results | Where-Object { -not $_.error }).Count
        $normalStop = @($raw.results | Where-Object { $_.stop_reason -eq 'stop' }).Count
        $groups = $raw.scene_consistency.$task
        $record.reports += [pscustomobject]@{arm=$arm;task=$task;rows=48;correct=$correct;format=$format;normal_stop=$normalStop;correct_groups=$groups.correct_groups;total_groups=$groups.total_groups;report=$report;report_sha256=Digest $report;case_sha256=Digest $caseFile;training_sha256=Digest $train}
        SaveJson $record "$out/contract.json"
    }
}
$record.status = 'completed-no-retuning'
SaveJson $record "$out/contract.json"
Write-Output "Completed one-time holdout; no tuning permitted from these results: $out"
