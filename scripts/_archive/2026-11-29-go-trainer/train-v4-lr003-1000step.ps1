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
function Evaluate([string]$Model, [string]$Name, [string]$Cases) {
    Run "eval $Name" @(
        'eval-reasoning', '-model', $Model, '-cases', $Cases, '-training', $training,
        '-persona', $persona, '-answer-format', 'proof', '-tokens', '64', '-out', "$run/$Name.raw.json"
    ) "$run/$Name.eval.log"
}
$run = 'out/reasoning-expansion/v4-lr003-1000step-v1'
$init = 'out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json'
$known500 = 'out/reasoning-expansion/v4-lr003-contrast-v1/step000500.json'
$training = 'data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl'
$persona = 'data/persona/rabbit.json'
$binary = 'out/reasoning-expansion/v4-answer-span-balance-v1/tinygpt.exe'
$sizeDev = 'data/reasoning-expansion/v4-all-kinds-v2/size-dev.proof.jsonl'
$infoDev = 'data/reasoning-expansion/v4-all-kinds-v2/information-dev.proof.jsonl'
$expected = @{
    $init = 'f298e0bd42b182072d40a2edef5633bf4d2c3bffead129cb2f594b5f800a5d6b'
    $known500 = 'a825739359ca38c0c6210faf73907adbbfd109e6b404549f311211771960cce8'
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
    question = 'With all data and settings fixed to the LR=0.0003 arm, does extending the same uninterrupted training trajectory from 500 to 1000 updates improve reasoning development scores?'
    comparison = 'one continuous seed42 trajectory; 500-update snapshot compared with 1000-update final checkpoint; same learning rate 0.0003, fixed v4 training rows, base checkpoint, batch, workers and sampler'
    initial_checkpoint = $init
    initial_checkpoint_sha256 = Digest $init
    expected_500_checkpoint = $known500
    expected_500_sha256 = Digest $known500
    training_file = $training
    training_sha256 = Digest $training
    architecture = '3 layers / 64 dim / 4 heads / 649 vocabulary / context 4096'
    optimizer = 'fresh Adam initialized once for the uninterrupted 1000-update run'
    seed = 42
    total_updates = 1000
    snapshot_updates = @(500, 1000)
    batch = 8
    workers = 4
    learning_rate = 0.0003
    sampler = 'uniform task-category then uniform row'
    target = 'generic proof target'
    evaluation = 'size and information development only; no opened-test tuning'
    binary_sha256 = Digest $binary
    runtime_solver = $false
    deployment = $false
}
SaveJson $contract (Join-Path $run 'contract.json')
$argsTrain = [string[]]@(
    'train-chat', '-data', $training, '-persona', $persona, '-init', $init, '-tokenizer-from-init',
    '-dim', '64', '-layers', '3', '-batch', '8', '-workers', '4', '-lr', '0.0003', '-seed', '42',
    '-steps', '1000', '-log-every', '100', '-save-every', '500', '-loss-samples', '96',
    '-final-answer-weight', '1', '-decision-loss-share', '0', '-out', "$run/step001000.json"
)
Run 'fixed LR 0.0003 1000-update trajectory' $argsTrain (Join-Path $run 'train.log')
if ((Digest "$run/step001000-step000500.json") -ne (Digest $known500)) { throw 'The 500-update snapshot did not reproduce the pinned LR contrast checkpoint.' }
Evaluate "$run/step001000-step000500.json" 'lr003-step500-size-dev' $sizeDev
Evaluate "$run/step001000-step000500.json" 'lr003-step500-information-dev' $infoDev
Evaluate "$run/step001000.json" 'lr003-step1000-size-dev' $sizeDev
Evaluate "$run/step001000.json" 'lr003-step1000-information-dev' $infoDev
$summary = [ordered]@{
    schema = 'v4-lr003-1000step-dev-only-v1'
    contract_sha256 = Digest (Join-Path $run 'contract.json')
    step500_sha256 = Digest "$run/step001000-step000500.json"
    step1000_sha256 = Digest "$run/step001000.json"
    raw_sha256 = @{}
    deployment = $false
}
foreach ($name in @('lr003-step500-size-dev','lr003-step500-information-dev','lr003-step1000-size-dev','lr003-step1000-information-dev')) {
    $summary.raw_sha256[$name] = Digest (Join-Path $run "$name.raw.json")
}
SaveJson $summary (Join-Path $run 'summary.json')
& python -B -X utf8 'scripts/summarize_v4_lr003_1000step.py'
if ($LASTEXITCODE -ne 0) { throw 'LR continuation aggregation failed.' }
Write-Output "Completed LR=0.0003 development-only 500/1000 update comparison: $run"
