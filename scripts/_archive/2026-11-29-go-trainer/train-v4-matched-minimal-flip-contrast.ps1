param()
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)))
function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function SaveJson($Value, [string]$Path) { $Value | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $Path -Encoding utf8 }

$package = 'data/reasoning-expansion/v4-matched-minimal-flips-v2'
$out = 'out/reasoning-expansion/v4-matched-minimal-flips-training-v3'
$binary = 'out/reasoning-expansion/v4-counterfactual-triplets-v1/tinygpt.exe'
$persona = 'data/persona/rabbit.json'
$init = 'out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json'
$controlCheckpoint = 'out/reasoning-expansion/v4-matched-minimal-flips-training-v2/control-step500.json'
$dataManifest = "$package/manifest.json"
foreach ($p in @($binary,$persona,$init,$controlCheckpoint,"$package/audit.json",$dataManifest,"$package/control-train.proof.jsonl","$package/treatment-train.proof.jsonl","$package/dev.proof.jsonl","$package/holdout.proof.jsonl")) {
    if (-not (Test-Path -LiteralPath $p)) { throw "Missing frozen input: $p" }
}
if (Test-Path -LiteralPath $out) { throw "Preserving existing run directory: $out" }
$audit = Get-Content -LiteralPath "$package/audit.json" -Raw -Encoding utf8 | ConvertFrom-Json
if ($audit.status -ne 'passed' -or $audit.rows.control -ne 4032 -or $audit.rows.treatment -ne 4032) { throw 'Data audit is not passing or row counts differ.' }
$base = Get-Content -LiteralPath $init -Raw -Encoding utf8 | ConvertFrom-Json
if ($base.config.vocab_size -ne 649 -or $base.config.context -ne 4096 -or $base.config.dim -ne 64 -or $base.config.layers -ne 3 -or $base.config.heads -ne 4) { throw 'Initial model configuration mismatch.' }
[void][IO.Directory]::CreateDirectory($out)

foreach ($split in @('dev','holdout')) {
    $rows = Get-Content -LiteralPath "$package/$split.proof.jsonl" -Encoding utf8 | ForEach-Object { $_ | ConvertFrom-Json }
    foreach ($task in @('size','information')) {
        $subset = @($rows | Where-Object { $_.category -eq $task })
        $path = "$out/$split-$task.proof.jsonl"
        $subset | ForEach-Object { $_ | ConvertTo-Json -Compress -Depth 20 } | Set-Content -LiteralPath $path -Encoding utf8
    }
}

$contract = [ordered]@{
    schema = 'v4-matched-minimal-flip-training-contrast-v1'
    status = 'running'
    hypothesis = 'Replacing a fixed number of ordinary rows with exact-query three-class worlds, where only the queried fact changes, improves evidence-conditioned answer changes.'
    only_intervention = 'training rows: 384 original rows replaced by 384 matched minimal-flip rows; same total rows, category/label marginals, checkpoint, architecture, tokenizer, sampler, optimizer settings and update budget.'
    start_checkpoint = $init; start_sha256 = Digest $init
    binary = $binary; binary_sha256 = Digest $binary
    persona = $persona; persona_sha256 = Digest $persona
    source_manifest_sha256 = Digest $dataManifest; data_audit_sha256 = Digest "$package/audit.json"
    train_hashes = @{ control = Digest "$package/control-train.proof.jsonl"; treatment = Digest "$package/treatment-train.proof.jsonl" }
    reused_control_checkpoint = $controlCheckpoint; reused_control_sha256 = Digest $controlCheckpoint
    dev_hashes = @{ size = Digest "$out/dev-size.proof.jsonl"; information = Digest "$out/dev-information.proof.jsonl" }
    holdout_hashes = @{ size = Digest "$out/holdout-size.proof.jsonl"; information = Digest "$out/holdout-information.proof.jsonl" }
    model = '3 layers / 64 dimensions / 4 heads / vocab 649 / max context 4096'
    optimizer = 'fresh Adam, lr=0.0008; seed=42; batch=8; workers=4; 500 updates; generic proof target; default token loss'
    sampler = 'sample-counterfactual-triplets, same exact final query and one yes/no/unknown row per task in every batch'
    decode = 'deterministic greedy proof generation, 64-token cap; strict answer parser; no inference-time solver'
    holdout_opened = $false; deployment = $false; arms = @()
}
SaveJson $contract "$out/contract.json"

foreach ($arm in @('treatment')) {
    $train = "$package/$arm-train.proof.jsonl"
    $model = "$out/$arm-step500.json"
    $args = [string[]]@('train-chat','-data',$train,'-persona',$persona,'-init',$init,'-tokenizer-from-init','-sample-counterfactual-triplets','-dim','64','-layers','3','-batch','8','-workers','4','-lr','0.0008','-seed','42','-steps','500','-log-every','100','-save-every','0','-final-answer-weight','1','-decision-loss-share','0','-out',$model)
    $env:GOMAXPROCS = '8'; $env:GOGC = '200'
    & $binary @args 2>&1 | Tee-Object -FilePath "$out/$arm-train.log"
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $model)) { throw "Training failed for $arm; inspect $out/$arm-train.log" }
    $contract.arms += [pscustomobject]@{ arm=$arm; checkpoint=$model; checkpoint_sha256=Digest $model; train_sha256=Digest $train }
    SaveJson $contract "$out/contract.json"
}

foreach ($arm in @('warm-start','control','treatment')) {
    $model = if ($arm -eq 'warm-start') { $init } elseif ($arm -eq 'control') { $controlCheckpoint } else { "$out/$arm-step500.json" }
    $training = if ($arm -eq 'treatment') { "$package/treatment-train.proof.jsonl" } else { "$package/control-train.proof.jsonl" }
    foreach ($task in @('size','information')) {
        $case = "$out/dev-$task.proof.jsonl"
        $report = "$out/$arm-$task-dev.raw.json"
        & $binary eval-reasoning -model $model -cases $case -training $training -persona $persona -answer-format proof -tokens 64 -out $report *> "$report.log"
        if ($LASTEXITCODE -ne 0) { throw "Dev evaluation failed for $arm/$task" }
    }
}
$contract.status = 'trained-dev-complete-holdout-pending'
SaveJson $contract "$out/contract.json"
Write-Output "Training and fixed development evaluation complete. Review dev outputs before the one-time holdout evaluation: $out"
