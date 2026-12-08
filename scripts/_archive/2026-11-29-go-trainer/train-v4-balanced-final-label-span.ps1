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
function Evaluate([string]$Arm, [string]$Task, [string]$Split, [string]$Cases) {
    $prefix = Join-Path $run "$Arm-$Task-$Split"
    Run "eval $Arm $Task $Split" @(
        'eval-reasoning', '-model', "$run/$Arm-step000500.json", '-cases', $Cases,
        '-training', $train, '-persona', $persona, '-answer-format', 'proof', '-tokens', '64',
        '-out', "$prefix.raw.json"
    ) "$prefix.eval.log"
}

$run = 'out/reasoning-expansion/v4-answer-span-balance-v1'
$init = 'out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json'
$train = 'data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl'
$persona = 'data/persona/rabbit.json'
$dataRoot = 'data/reasoning-expansion/v4-all-kinds-v2'
$go = Join-Path $env:USERPROFILE 'go/go1.27.2/bin/go.exe'
$goVersion = (& $go version).Trim()
$expected = @{
    $init = 'f298e0bd42b182072d40a2edef5633bf4d2c3bffe ad129cb2f594b5f800a5d6b'.Replace(' ', '')
    $train = '8516d229fa7f39aeccaa15ace94e317c314818c4db8d4cece9f89d5cbcc44efd'
    $persona = '14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51'
}
foreach ($path in $expected.Keys) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing pinned artifact: $path" }
    if ((Digest $path) -ne $expected[$path]) { throw "Pinned artifact changed: $path" }
}
if (Test-Path -LiteralPath $run) { throw "Preserve existing output: $run" }
New-Item -ItemType Directory -Path $run | Out-Null
$binary = Join-Path $run 'tinygpt.exe'
& $go build -o $binary . *> (Join-Path $run 'build.log')
if ($LASTEXITCODE -ne 0) { throw 'Go build failed; inspect build.log' }

$contract = [ordered]@{
    created_utc = [DateTime]::UtcNow.ToString('o')
    question = 'Does equal total class-label span weight reduce the four-character unknown label bias?'
    single_variable = 'treatment alone applies per-token weight 1/label-token-count to 是/否/无法确定 in canonical final answer span; all other tokens weight 1'
    control = 'same new binary, default token-mean loss'
    treatment = 'same new binary plus -balance-final-label-span'
    initial_checkpoint = $init
    initial_checkpoint_sha256 = Digest $init
    training_data = $train
    training_data_sha256 = Digest $train
    persona = $persona
    persona_sha256 = Digest $persona
    architecture = 'same as initial checkpoint: 3 layers / 64 dim / 4 heads / 649 token vocabulary / context 4096'
    optimizer = 'fresh Adam for both arms; no resumed state'
    seed = 42
    updates_per_arm = 500
    batch = 8
    workers = 4
    learning_rate = 0.0008
    sampler = 'same category-balanced training sampler and same seed'
    answer_format = 'same canonical proof target'
    go_sdk = $go
    go_version = $goVersion
    build_sha256 = Digest $binary
    dev_selection = 'report both; no selection or follow-up parameter search'
    opened_test_policy = 'v4 test is already opened; use only as fixed diagnostic regression, never blind evidence'
    deployment = $false
}
SaveJson $contract (Join-Path $run 'contract.json')

$common = [string[]]@(
    'train-chat', '-data', $train, '-persona', $persona, '-init', $init, '-tokenizer-from-init',
    '-dim', '64', '-layers', '3', '-batch', '8', '-workers', '4', '-lr', '0.0008',
    '-seed', '42', '-steps', '500', '-log-every', '100', '-save-every', '0',
    '-loss-samples', '96', '-final-answer-weight', '1', '-decision-loss-share', '0'
)
Run 'control training' (@($common) + @('-out', "$run/control-step000500.json")) (Join-Path $run 'control-train.log')
Run 'treatment training' (@($common) + @('-balance-final-label-span', '-out', "$run/treatment-step000500.json")) (Join-Path $run 'treatment-train.log')

foreach ($arm in @('control', 'treatment')) {
    $checkpoint = "$run/$arm-step000500.json"
    Evaluate $arm 'size' 'dev' "$dataRoot/size-dev.proof.jsonl"
    Evaluate $arm 'information' 'dev' "$dataRoot/information-dev.proof.jsonl"
    Evaluate $arm 'size' 'opened-test' "$dataRoot/size-test.proof.jsonl"
    Evaluate $arm 'information' 'opened-test' "$dataRoot/information-test.proof.jsonl"
}

$summary = [ordered]@{
    schema = 'v4-answer-span-balance-single-variable-v1'
    contract_sha256 = Digest (Join-Path $run 'contract.json')
    binary_sha256 = Digest $binary
    checkpoints_sha256 = @{
        control = Digest "$run/control-step000500.json"
        treatment = Digest "$run/treatment-step000500.json"
    }
    eval_files_sha256 = @{}
    status = 'trained-and-evaluated'
    reasoning_claim = 'not established; inspect exact accuracy, confusion, and complete-scene consistency'
    test_is_blind = $false
    deployment = $false
}
foreach ($arm in @('control', 'treatment')) {
    foreach ($task in @('size', 'information')) {
        foreach ($split in @('dev', 'opened-test')) {
            $key = "$arm-$task-$split"
            $summary.eval_files_sha256[$key] = Digest (Join-Path $run "$key.raw.json")
        }
    }
}
SaveJson $summary (Join-Path $run 'summary.json')
& python -B -X utf8 'scripts/summarize_v4_answer_span_balance.py'
if ($LASTEXITCODE -ne 0) { throw 'Offline metrics aggregation failed.' }
Write-Output "Completed matched 500-step loss-weight experiment: $run"
