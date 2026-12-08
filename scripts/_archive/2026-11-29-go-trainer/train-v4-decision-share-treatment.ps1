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
function Evaluate([string]$Task, [string]$Split, [string]$Cases) {
    $prefix = Join-Path $run "treatment-$Task-$Split"
    Run "eval $Task $Split" @(
        'eval-reasoning', '-model', "$run/treatment-step000500.json", '-cases', $Cases,
        '-training', $train, '-persona', $persona, '-answer-format', 'proof', '-tokens', '64',
        '-out', "$prefix.raw.json"
    ) "$prefix.eval.log"
}

$run = 'out/reasoning-expansion/v4-answer-decision-share-v1'
$spanRun = 'out/reasoning-expansion/v4-answer-span-balance-v1'
$init = 'out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json'
$train = 'data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl'
$persona = 'data/persona/rabbit.json'
$dataRoot = 'data/reasoning-expansion/v4-all-kinds-v2'
$binary = "$spanRun/tinygpt.exe"
$expected = @{
    $init = 'f298e0bd42b182072d40a2edef5633bf4d2c3bffead129cb2f594b5f800a5d6b'
    $train = '8516d229fa7f39aeccaa15ace94e317c314818c4db8d4cece9f89d5cbcc44efd'
    $persona = '14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51'
    "$spanRun/control-step000500.json" = '1c0ed1483a85c6a0e729125bbEDc93ddaff08aa53d5f79bb979cb344525efa06'.ToLowerInvariant()
}
foreach ($path in $expected.Keys) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing pinned artifact: $path" }
    if ((Digest $path) -ne $expected[$path]) { throw "Pinned artifact changed: $path" }
}
if (Test-Path -LiteralPath $run) { throw "Preserve existing output: $run" }
New-Item -ItemType Directory -Path $run | Out-Null

$spanContract = Get-Content "$spanRun/contract.json" -Raw | ConvertFrom-Json
if ((Digest $binary) -ne $spanContract.build_sha256) { throw 'The evaluation/training binary no longer matches its pinned contract.' }
$contract = [ordered]@{
    created_utc = [DateTime]::UtcNow.ToString('o')
    question = 'Does a larger gradient share for the first class-decision character improve fact-conditioned answer selection?'
    single_variable = 'set decision-loss-share from 0 to 0.5; all data, tokens, model, seed, sampler, updates, and other losses stay fixed'
    control_checkpoint = "$spanRun/control-step000500.json"
    control_checkpoint_sha256 = Digest "$spanRun/control-step000500.json"
    initial_checkpoint = $init
    initial_checkpoint_sha256 = Digest $init
    training_data = $train
    training_data_sha256 = Digest $train
    persona = $persona
    persona_sha256 = Digest $persona
    architecture = 'same as initial checkpoint: 3 layers / 64 dim / 4 heads / 649 token vocabulary / context 4096'
    optimizer = 'fresh Adam; control was independently trained with fresh Adam from the same exact initialization'
    seed = 42
    updates = 500
    batch = 8
    workers = 4
    learning_rate = 0.0008
    decision_loss_share = 0.5
    comparison_control_decision_loss_share = 0
    sampler = 'same category-balanced sampler and seed'
    proof_target = 'same canonical proof target'
    binary_sha256 = Digest $binary
    go_version = $spanContract.go_version
    development = 'report only; no selection or follow-up tuning'
    test_policy = 'v4 test was already opened; diagnostic regression only, not blind evidence'
    deployment = $false
}
SaveJson $contract (Join-Path $run 'contract.json')

$trainArgs = [string[]]@(
    'train-chat', '-data', $train, '-persona', $persona, '-init', $init, '-tokenizer-from-init',
    '-dim', '64', '-layers', '3', '-batch', '8', '-workers', '4', '-lr', '0.0008',
    '-seed', '42', '-steps', '500', '-log-every', '100', '-save-every', '0',
    '-loss-samples', '96', '-final-answer-weight', '1', '-decision-loss-share', '0.5',
    '-out', "$run/treatment-step000500.json"
)
Run 'treatment training' $trainArgs (Join-Path $run 'treatment-train.log')
Evaluate 'size' 'dev' "$dataRoot/size-dev.proof.jsonl"
Evaluate 'information' 'dev' "$dataRoot/information-dev.proof.jsonl"
Evaluate 'size' 'opened-test' "$dataRoot/size-test.proof.jsonl"
Evaluate 'information' 'opened-test' "$dataRoot/information-test.proof.jsonl"

$summary = [ordered]@{
    schema = 'v4-answer-decision-share-single-variable-v1'
    contract_sha256 = Digest (Join-Path $run 'contract.json')
    binary_sha256 = Digest $binary
    treatment_checkpoint_sha256 = Digest "$run/treatment-step000500.json"
    control_metrics = "$spanRun/metrics.json"
    treatment_eval_hashes = @{}
    status = 'trained-and-evaluated'
    interpretation = 'compare per-class recall and complete scene consistency; overall accuracy is insufficient'
    test_is_blind = $false
    deployment = $false
}
foreach ($task in @('size', 'information')) {
    foreach ($split in @('dev', 'opened-test')) {
        $name = "treatment-$task-$split"
        $summary.treatment_eval_hashes[$name] = Digest (Join-Path $run "$name.raw.json")
    }
}
SaveJson $summary (Join-Path $run 'summary.json')
& python -B -X utf8 'scripts/summarize_v4_decision_share.py'
if ($LASTEXITCODE -ne 0) { throw 'Offline metrics aggregation failed.' }
Write-Output "Completed fixed v4 decision-share treatment: $run"
