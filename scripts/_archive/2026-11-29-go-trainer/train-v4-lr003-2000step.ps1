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
        'eval-reasoning', '-model', "$run/step002000.json", '-cases', $Cases,
        '-training', $training, '-persona', $persona, '-answer-format', 'proof', '-tokens', '64',
        '-out', "$run/$Name.raw.json"
    ) "$run/$Name.eval.log"
}

$run = 'out/reasoning-expansion/v4-lr003-2000step-v1'
$init = 'out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json'
$expected1000 = 'out/reasoning-expansion/v4-lr003-1000step-v1/step001000.json'
$training = 'data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl'
$persona = 'data/persona/rabbit.json'
$dataRoot = 'data/reasoning-expansion/v4-all-kinds-v2'
$sizeDev = "$dataRoot/size-dev.proof.jsonl"
$infoDev = "$dataRoot/information-dev.proof.jsonl"
$binary = 'out/reasoning-expansion/v4-answer-span-balance-v1/tinygpt.exe'
$expected = @{
    $init = 'f298e0bd42b182072d40a2edef5633bf4d2c3bffead129cb2f594b5f800a5d6b'
    $expected1000 = '2ef26d0b57a586848c307bf68ab848bf968be8a2743017aee2a9484fdd38e08a'
    $training = '8516d229fa7f39aeccaa15ace94e317c314818c4db8d4cece9f89d5cbcc44efd'
    $persona = '14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51'
    $sizeDev = 'cf033e27d574c9d004577d2af78103b549e667d4ef5f69c4f75b0eb18480a442'
    $infoDev = '62d86f29c5443406368088527554516da01f528b796af69403fa2a468f0e02d4'
    $binary = '49aba71a7c334058383654143275610a395a8c9c2dab18a74f42ae8bc4c0da2b'
}
foreach ($path in $expected.Keys) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing pinned artifact: $path" }
    if ((Digest $path) -ne $expected[$path]) { throw "Pinned artifact changed: $path" }
}
if (Test-Path -LiteralPath $run) { throw "Preserve existing output: $run" }
New-Item -ItemType Directory -Path $run | Out-Null
$contract = [ordered]@{
    created_utc = [DateTime]::UtcNow.ToString('o')
    question = 'Does doubling only the continuous training update budget improve free-generation fit and reasoning on fixed v4 data at LR 0.0003?'
    single_variable = 'total updates 1000 to 2000; same initialization, data, seed, LR, Adam, batch, workers, sampler and proof target'
    initial_checkpoint = $init
    initial_checkpoint_sha256 = Digest $init
    matched_1000_step_checkpoint = $expected1000
    matched_1000_step_sha256 = Digest $expected1000
    training_file = $training
    training_sha256 = Digest $training
    architecture = '3 layers / 64 dim / 4 heads / 649 vocabulary / context 4096'
    optimizer = 'one fresh Adam, uninterrupted trajectory'
    seed = 42
    total_updates = 2000
    snapshot_updates = @(1000, 2000)
    batch = 8
    workers = 4
    learning_rate = 0.0003
    decision_loss_share = 0
    sampler = 'uniform task-category then uniform row'
    target = 'generic proof target'
    evaluation = 'fixed development sets only; no opened test'
    binary_sha256 = Digest $binary
    runtime_solver = $false
    deployment = $false
}
SaveJson $contract (Join-Path $run 'contract.json')
$trainArgs = [string[]]@(
    'train-chat', '-data', $training, '-persona', $persona, '-init', $init, '-tokenizer-from-init',
    '-dim', '64', '-layers', '3', '-batch', '8', '-workers', '4', '-lr', '0.0003', '-seed', '42',
    '-steps', '2000', '-log-every', '100', '-save-every', '1000', '-loss-samples', '96',
    '-final-answer-weight', '1', '-decision-loss-share', '0', '-out', "$run/step002000.json"
)
Run 'fixed LR 0.0003 2000-update trajectory' $trainArgs (Join-Path $run 'train.log')
if ((Digest "$run/step002000-step001000.json") -ne (Digest $expected1000)) { throw 'The 1000-update snapshot did not reproduce the pinned checkpoint.' }
Evaluate 'size-dev' $sizeDev
Evaluate 'information-dev' $infoDev
$summary = [ordered]@{
    schema = 'v4-lr003-2000step-single-variable-v1'
    contract_sha256 = Digest (Join-Path $run 'contract.json')
    step1000_sha256 = Digest "$run/step002000-step001000.json"
    step2000_sha256 = Digest "$run/step002000.json"
    raw_sha256 = @{
        'size-dev' = Digest "$run/size-dev.raw.json"
        'information-dev' = Digest "$run/information-dev.raw.json"
    }
    deployment = $false
}
SaveJson $summary (Join-Path $run 'summary.json')
& python -B -X utf8 'scripts/summarize_v4_lr003_2000step.py'
if ($LASTEXITCODE -ne 0) { throw 'LR 2000-step aggregation failed.' }
Write-Output "Completed fixed LR=0.0003 1000-vs-2000 development comparison: $run"
