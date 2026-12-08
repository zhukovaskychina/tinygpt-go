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
    $prefix = Join-Path $run "seed43-$Task-$Split"
    Run "eval seed43 $Task $Split" @(
        'eval-reasoning', '-model', "$run/step000500.json", '-cases', $Cases,
        '-training', $training, '-persona', $persona, '-answer-format', 'proof', '-tokens', '64',
        '-out', "$prefix.raw.json"
    ) "$prefix.eval.log"
}

$run = 'out/reasoning-expansion/v4-seed-contrast-v1'
$init = 'out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json'
$control = 'out/reasoning-expansion/v4-answer-span-balance-v1/control-step000500.json'
$training = 'data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl'
$persona = 'data/persona/rabbit.json'
$dataRoot = 'data/reasoning-expansion/v4-all-kinds-v2'
$directHoldout = 'data/reasoning-expansion/direct-fact-augmentation-v1/direct-holdout.jsonl'
$binary = 'out/reasoning-expansion/v4-answer-span-balance-v1/tinygpt.exe'

$expected = @{
    $init = 'f298e0bd42b182072d40a2edef5633bf4d2c3bffead129cb2f594b5f800a5d6b'
    $control = '1c0ed1483a85c6a0e729125bbedc93ddaff08aa53d5f79bb979cb344525efa06'
    $training = '8516d229fa7f39aeccaa15ace94e317c314818c4db8d4cece9f89d5cbcc44efd'
    $persona = '14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51'
    $directHoldout = '0853f8d6dda3849a671ea2bb3a8431bad52d610ff6f35c810698131fdb54e1cb'
    $binary = '49aba71a7c334058383654143275610a395a8c9c2dab18a74f42ae8bc4c0da2b'
}
foreach ($path in $expected.Keys) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing pinned artifact: $path" }
    if ((Digest $path) -ne $expected[$path]) { throw "Pinned artifact changed: $path" }
}
if (Test-Path -LiteralPath $run) { throw "Preserve existing output: $run" }
New-Item -ItemType Directory -Path $run | Out-Null
$sourceContract = Get-Content 'out/reasoning-expansion/v4-answer-span-balance-v1/contract.json' -Raw | ConvertFrom-Json
$contract = [ordered]@{
    created_utc = [DateTime]::UtcNow.ToString('o')
    question = 'How sensitive is fixed v4 optimization and fact-conditioned accuracy to one training random seed?'
    single_variable = 'seed 42 to seed 43 only; same initial checkpoint, data bytes, architecture, optimizer type/state, updates, batch, workers, learning rate, loss and evaluation'
    initial_checkpoint = $init
    initial_checkpoint_sha256 = Digest $init
    seed42_control_checkpoint = $control
    seed42_control_sha256 = Digest $control
    training_file = $training
    training_sha256 = Digest $training
    persona_sha256 = Digest $persona
    direct_diagnostic_sha256 = Digest $directHoldout
    architecture = '3 layers / 64 dim / 4 heads / 649 vocabulary / context 4096'
    optimizer = 'fresh Adam in both arms'
    seed_control = 42
    seed_treatment = 43
    updates_per_arm = 500
    batch = 8
    workers = 4
    learning_rate = 0.0008
    sampler = 'same uniform-task then uniform-row sampler'
    target = 'same canonical generic proof target'
    decode = 'deterministic greedy proof format; 64 output tokens'
    binary_sha256 = Digest $binary
    go_version = $sourceContract.go_version
    opened_test_policy = 'all v4 test splits were previously opened; regression only, not blind evidence'
    runtime_solver = $false
    deployment = $false
}
SaveJson $contract (Join-Path $run 'contract.json')

$trainArgs = [string[]]@(
    'train-chat', '-data', $training, '-persona', $persona, '-init', $init, '-tokenizer-from-init',
    '-dim', '64', '-layers', '3', '-batch', '8', '-workers', '4', '-lr', '0.0008',
    '-seed', '43', '-steps', '500', '-log-every', '100', '-save-every', '0',
    '-loss-samples', '96', '-final-answer-weight', '1', '-decision-loss-share', '0',
    '-out', "$run/step000500.json"
)
Run 'seed43 matched training' $trainArgs (Join-Path $run 'train.log')

Evaluate 'diagnostic' 'direct-holdout' $directHoldout
Evaluate 'size' 'dev' "$dataRoot/size-dev.proof.jsonl"
Evaluate 'information' 'dev' "$dataRoot/information-dev.proof.jsonl"
Evaluate 'size' 'opened-test' "$dataRoot/size-test.proof.jsonl"
Evaluate 'information' 'opened-test' "$dataRoot/information-test.proof.jsonl"

$summary = [ordered]@{
    schema = 'v4-seed-contrast-v1'
    contract_sha256 = Digest (Join-Path $run 'contract.json')
    treatment_checkpoint_sha256 = Digest "$run/step000500.json"
    control_direct_raw = 'out/reasoning-expansion/v4-direct-fact-augmentation-v1/control-diagnostic-direct-holdout.raw.json'
    control_metrics = 'out/reasoning-expansion/v4-answer-span-balance-v1/metrics.json'
    treatment_eval_hashes = @{}
    status = 'trained-and-evaluated'
    opened_test_is_blind = $false
    deployment = $false
}
foreach ($name in @('diagnostic-direct-holdout','size-dev','information-dev','size-opened-test','information-opened-test')) {
    $summary.treatment_eval_hashes[$name] = Digest (Join-Path $run "seed43-$name.raw.json")
}
SaveJson $summary (Join-Path $run 'summary.json')
& python -B -X utf8 'scripts/summarize_v4_seed_contrast.py'
if ($LASTEXITCODE -ne 0) { throw 'Seed contrast aggregation failed.' }
Write-Output "Completed single-seed contrast: $run"
