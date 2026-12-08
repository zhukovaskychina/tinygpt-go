param()
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
Set-Location -LiteralPath $root

function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function SaveJson($Value, [string]$Path) {
    if (Test-Path -LiteralPath $Path) { throw "Preserve existing artifact: $Path" }
    $Value | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $Path -Encoding utf8
}
function Run([string]$Name, [string[]]$Arguments, [string]$Log) {
    & $binary @Arguments *> $Log
    if ($LASTEXITCODE -ne 0) { throw "$Name failed; preserve and inspect $Log" }
}
function Evaluate([string]$Arm, [string]$Task, [string]$Split, [string]$Model, [string]$Cases) {
    $prefix = Join-Path $run "$Arm-$Task-$Split"
    Run "eval $Arm $Task $Split" @(
        'eval-reasoning', '-model', $Model, '-cases', $Cases,
        '-training', $baseTrain, '-persona', $persona, '-answer-format', 'proof', '-tokens', '64',
        '-out', "$prefix.raw.json"
    ) "$prefix.eval.log"
}

$run = 'out/reasoning-expansion/v4-direct-fact-augmentation-v1'
$augmentation = 'data/reasoning-expansion/direct-fact-augmentation-v1'
$init = 'out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json'
$baseTrain = 'data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl'
$treatmentTrain = "$augmentation/combined-train-augmented.proof.jsonl"
$persona = 'data/persona/rabbit.json'
$dataRoot = 'data/reasoning-expansion/v4-all-kinds-v2'
$binary = 'out/reasoning-expansion/v4-answer-span-balance-v1/tinygpt.exe'
$expected = @{
    $init = 'f298e0bd42b182072d40a2edef5633bf4d2c3bffead129cb2f594b5f800a5d6b'
    $baseTrain = '8516d229fa7f39aeccaa15ace94e317c314818c4db8d4cece9f89d5cbcc44efd'
    $treatmentTrain = '9fff74d34e3928124e541da35dd8ee34cae9be1aaf36b952d9a58fbd5038cd4c'
    $persona = '14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51'
    $binary = '49aba71a7c334058383654143275610a395a8c9c2dab18a74f42ae8bc4c0da2b'
}
foreach ($path in $expected.Keys) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing pinned artifact: $path" }
    if ((Digest $path) -ne $expected[$path]) { throw "Pinned artifact changed: $path" }
}
if (Test-Path -LiteralPath $run) { throw "Preserve existing output: $run" }
New-Item -ItemType Directory -Path $run | Out-Null
$dataManifest = Get-Content "$augmentation/manifest.json" -Raw | ConvertFrom-Json
$sourceContract = Get-Content 'out/reasoning-expansion/v4-answer-span-balance-v1/contract.json' -Raw | ConvertFrom-Json
$contract = [ordered]@{
    created_utc = [DateTime]::UtcNow.ToString('o')
    question = 'Does adding balanced one-fact examples improve unseen-query direct counterfactual performance without regressing multi-fact reasoning?'
    single_variable = 'treatment adds 228 direct one-fact examples (balanced by task and answer); architecture, tokenizer, optimizer, sampler, seed, and updates remain fixed'
    control_checkpoint = 'out/reasoning-expansion/v4-answer-span-balance-v1/control-step000500.json'
    control_checkpoint_sha256 = Digest 'out/reasoning-expansion/v4-answer-span-balance-v1/control-step000500.json'
    initial_checkpoint = $init
    initial_checkpoint_sha256 = Digest $init
    base_training_file = $baseTrain
    base_training_sha256 = Digest $baseTrain
    treatment_training_file = $treatmentTrain
    treatment_training_sha256 = Digest $treatmentTrain
    augmentation_manifest_sha256 = Digest "$augmentation/manifest.json"
    diagnostic_query_groups_disjoint_from_augmentation = $true
    diagnostic_pairs_and_rows = $dataManifest.generation.diagnostic_rows
    architecture = 'same as initial checkpoint: 3 layers / 64 dim / 4 heads / 649 vocabulary / context 4096'
    optimizer = 'fresh Adam in both matched arms'
    seed = 42
    updates = 500
    batch = 8
    workers = 4
    learning_rate = 0.0008
    sampler = 'unchanged category-balanced: uniform task, then uniform row'
    target = 'unchanged canonical generic proof target'
    binary_sha256 = Digest $binary
    go_version = $sourceContract.go_version
    opened_test_policy = 'v4 test was previously opened; regression only, not blind evidence'
    runtime_solver = $false
    deployment = $false
}
SaveJson $contract (Join-Path $run 'contract.json')

$trainArgs = [string[]]@(
    'train-chat', '-data', $treatmentTrain, '-persona', $persona, '-init', $init, '-tokenizer-from-init',
    '-dim', '64', '-layers', '3', '-batch', '8', '-workers', '4', '-lr', '0.0008',
    '-seed', '42', '-steps', '500', '-log-every', '100', '-save-every', '0',
    '-loss-samples', '96', '-final-answer-weight', '1', '-decision-loss-share', '0',
    '-out', "$run/treatment-step000500.json"
)
Run 'direct fact augmentation training' $trainArgs (Join-Path $run 'treatment-train.log')

Evaluate 'control' 'diagnostic' 'direct-holdout' 'out/reasoning-expansion/v4-answer-span-balance-v1/control-step000500.json' "$augmentation/direct-holdout.jsonl"
Evaluate 'treatment' 'diagnostic' 'direct-holdout' "$run/treatment-step000500.json" "$augmentation/direct-holdout.jsonl"
Evaluate 'treatment' 'size' 'dev' "$run/treatment-step000500.json" "$dataRoot/size-dev.proof.jsonl"
Evaluate 'treatment' 'information' 'dev' "$run/treatment-step000500.json" "$dataRoot/information-dev.proof.jsonl"
Evaluate 'treatment' 'size' 'opened-test' "$run/treatment-step000500.json" "$dataRoot/size-test.proof.jsonl"
Evaluate 'treatment' 'information' 'opened-test' "$run/treatment-step000500.json" "$dataRoot/information-test.proof.jsonl"

$summary = [ordered]@{
    schema = 'v4-direct-fact-augmentation-single-variable-v1'
    contract_sha256 = Digest (Join-Path $run 'contract.json')
    treatment_checkpoint_sha256 = Digest "$run/treatment-step000500.json"
    treatment_eval_hashes = @{}
    control_metrics = 'out/reasoning-expansion/v4-answer-span-balance-v1/metrics.json'
    status = 'trained-and-evaluated'
    diagnostic_is_blind = $false
    opened_test_is_blind = $false
    deployment = $false
}
foreach ($name in @('control-diagnostic-direct-holdout','treatment-diagnostic-direct-holdout','treatment-size-dev','treatment-information-dev','treatment-size-opened-test','treatment-information-opened-test')) {
    $summary.treatment_eval_hashes[$name] = Digest (Join-Path $run "$name.raw.json")
}
SaveJson $summary (Join-Path $run 'summary.json')
& python -B -X utf8 'scripts/summarize_v4_direct_fact_augmentation.py'
if ($LASTEXITCODE -ne 0) { throw 'Direct-fact augmentation metrics aggregation failed.' }
Write-Output "Completed matched direct-fact augmentation run: $run"
