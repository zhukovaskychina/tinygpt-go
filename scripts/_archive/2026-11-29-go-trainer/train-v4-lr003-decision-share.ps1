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
function Evaluate([string]$Name, [string]$Cases) {
    Run "eval $Name" @(
        'eval-reasoning', '-model', "$run/step000500.json", '-cases', $Cases,
        '-training', $training, '-persona', $persona, '-answer-format', 'proof', '-tokens', '64',
        '-out', "$run/$Name.raw.json"
    ) "$run/$Name.eval.log"
}

$run = 'out/reasoning-expansion/v4-lr003-decision-share-v1'
$init = 'out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json'
$control = 'out/reasoning-expansion/v4-lr003-contrast-v1/step000500.json'
$training = 'data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl'
$persona = 'data/persona/rabbit.json'
$dataRoot = 'data/reasoning-expansion/v4-all-kinds-v2'
$binary = 'out/reasoning-expansion/v4-answer-span-balance-v1/tinygpt.exe'
$expected = @{
    $init = 'f298e0bd42b182072d40a2edef5633bf4d2c3bffead129cb2f594b5f800a5d6b'
    $control = 'a825739359ca38c0c6210faf73907adbbfd109e6b404549f311211771960cce8'
    $training = '8516d229fa7f39aeccaa15ace94e317c314818c4db8d4cece9f89d5cbcc44efd'
    $persona = '14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51'
    $binary = '49aba71a7c334058383654143275610a395a8c9c2dab18a74f42ae8bc4c0da2b'
}
foreach ($path in $expected.Keys) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing pinned artifact: $path" }
    if ((Digest $path) -ne $expected[$path]) { throw "Pinned artifact changed: $path" }
}
if (Test-Path -LiteralPath $run) { throw "Preserve existing output: $run" }
New-Item -ItemType Directory -Path $run | Out-Null
$controlMetrics = Get-Content 'out/reasoning-expansion/v4-lr003-contrast-v1/metrics.json' -Raw | ConvertFrom-Json
$contract = [ordered]@{
    created_utc = [DateTime]::UtcNow.ToString('o')
    question = 'With the same low-LR trajectory, does allocating half of each example loss to the final decision token improve fact-conditioned generation?'
    single_variable = 'decision-loss-share 0 versus 0.5; training data, initialization, seed, Adam, sampler, updates, batch, workers, LR and target held fixed'
    initial_checkpoint = $init
    initial_checkpoint_sha256 = Digest $init
    low_lr_uniform_control_checkpoint = $control
    low_lr_uniform_control_sha256 = Digest $control
    training_file = $training
    training_sha256 = Digest $training
    architecture = '3 layers / 64 dim / 4 heads / 649 vocabulary / context 4096'
    optimizer = 'fresh Adam in both matched arms'
    seed = 42
    updates_per_arm = 500
    batch = 8
    workers = 4
    learning_rate = 0.0003
    control_decision_loss_share = 0
    treatment_decision_loss_share = 0.5
    sampler = 'uniform task-category then uniform row'
    target = 'same canonical generic proof target'
    decode = 'deterministic greedy proof format; 64 output tokens'
    binary_sha256 = Digest $binary
    opened_test_policy = 'development only; no test split evaluated in this contrast'
    deployment = $false
}
SaveJson $contract (Join-Path $run 'contract.json')
$trainArgs = [string[]]@(
    'train-chat', '-data', $training, '-persona', $persona, '-init', $init, '-tokenizer-from-init',
    '-dim', '64', '-layers', '3', '-batch', '8', '-workers', '4', '-lr', '0.0003',
    '-seed', '42', '-steps', '500', '-log-every', '100', '-save-every', '0', '-loss-samples', '96',
    '-final-answer-weight', '1', '-decision-loss-share', '0.5', '-out', "$run/step000500.json"
)
Run 'LR 0.0003 decision-loss-share treatment' $trainArgs (Join-Path $run 'train.log')
Evaluate 'size-dev' "$dataRoot/size-dev.proof.jsonl"
Evaluate 'information-dev' "$dataRoot/information-dev.proof.jsonl"
$summary = [ordered]@{
    schema = 'v4-lr003-decision-share-single-variable-v1'
    contract_sha256 = Digest (Join-Path $run 'contract.json')
    treatment_checkpoint_sha256 = Digest "$run/step000500.json"
    control_metrics = 'out/reasoning-expansion/v4-lr003-contrast-v1/metrics.json'
    treatment_eval_hashes = @{
        'size-dev' = Digest "$run/size-dev.raw.json"
        'information-dev' = Digest "$run/information-dev.raw.json"
    }
    status = 'trained-and-evaluated'
    deployment = $false
}
SaveJson $summary (Join-Path $run 'summary.json')
& python -B -X utf8 'scripts/summarize_v4_lr003_decision_share.py'
if ($LASTEXITCODE -ne 0) { throw 'Decision-share aggregation failed.' }
Write-Output "Completed fixed v4 low-LR decision-share contrast: $run"
