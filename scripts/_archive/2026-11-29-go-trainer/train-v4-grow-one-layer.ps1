param()
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
Set-Location -LiteralPath $root
function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function Run([string]$Name, [string[]]$Arguments, [string]$Log) {
    & $binary @Arguments *> $Log
    if ($LASTEXITCODE -ne 0) { throw "$Name failed; preserve and inspect $Log" }
}
function Evaluate([string]$Name, [string]$Cases) {
    Run "eval $Name" @(
        'eval-reasoning', '-model', "$run/step001000.json", '-cases', $Cases,
        '-training', $training, '-persona', $persona, '-answer-format', 'proof', '-tokens', '64',
        '-out', "$run/$Name.raw.json"
    ) "$run/$Name.eval.log"
}

$run = 'out/reasoning-expansion/v4-grow-one-layer-v1'
$init = 'out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json'
$control = 'out/reasoning-expansion/v4-lr003-1000step-v1/step001000.json'
$training = 'data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl'
$persona = 'data/persona/rabbit.json'
$sizeDev = 'data/reasoning-expansion/v4-all-kinds-v2/size-dev.proof.jsonl'
$infoDev = 'data/reasoning-expansion/v4-all-kinds-v2/information-dev.proof.jsonl'
$binary = 'out/reasoning-expansion/v4-answer-span-balance-v1/tinygpt.exe'
$expected = @{
    $init = 'f298e0bd42b182072d40a2edef5633bf4d2c3bffead129cb2f594b5f800a5d6b'
    $control = '2ef26d0b57a586848c307bf68ab848bf968be8a2743017aee2a9484fdd38e08a'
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
if (Test-Path -LiteralPath $run) { throw "Preserve existing experiment output: $run" }
New-Item -ItemType Directory -Path $run | Out-Null

$contract = [ordered]@{
    created_utc = [DateTime]::UtcNow.ToString('o')
    hypothesis = 'The model can select an answer when the conclusion is supplied, but not derive it from support facts; one extra learnable Transformer residual layer may improve facts-to-answer mapping.'
    single_variable = '3 layers -> 4 layers using identity-initialized residual growth; preserve every original checkpoint parameter, all data and other training settings fixed'
    initialization = 'v4 step500 checkpoint; old layers/head/tokenizer copied exactly; added layer output projections zeroed to preserve the function at step 0; fresh Adam for both matched runs'
    initial_checkpoint = $init
    initial_checkpoint_sha256 = Digest $init
    matched_three_layer_control = $control
    matched_three_layer_control_sha256 = Digest $control
    training_file = $training
    training_sha256 = Digest $training
    architecture = 'treatment 4 layers / 64 dim / 4 heads / 649 vocabulary / context 4096; control 3 layers with all other settings identical'
    seed = 42
    updates = 1000
    batch = 8
    workers = 4
    learning_rate = 0.0003
    optimizer = 'fresh Adam initialized on the copied+identity-grown model; baseline is the existing fresh-Adam 3-layer run'
    sampler = 'uniform task-category then uniform row; same seed and fixed source file'
    target = 'original generic proof targets; unchanged'
    evaluation = 'same previously opened fixed development sets, greedy proof, 64-token budget; test split not read'
    binary_sha256 = Digest $binary
    deployment = $false
}
$contract | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath "$run/contract.json" -Encoding utf8

$argsTrain = [string[]]@(
    'train-chat', '-data', $training, '-persona', $persona, '-init', $init, '-tokenizer-from-init',
    '-dim', '64', '-layers', '4', '-grow-layer', '-batch', '8', '-workers', '4', '-lr', '0.0003', '-seed', '42',
    '-steps', '1000', '-log-every', '100', '-save-every', '500', '-loss-samples', '96',
    '-final-answer-weight', '1', '-decision-loss-share', '0', '-out', "$run/step001000.json"
)
Run 'fixed-data one-layer growth training' $argsTrain "$run/train.log"
Evaluate 'size-dev' $sizeDev
Evaluate 'information-dev' $infoDev
$summary = [ordered]@{
    schema = 'v4-grow-one-layer-v1'
    contract_sha256 = Digest "$run/contract.json"
    checkpoint_sha256 = Digest "$run/step001000.json"
    size_dev_sha256 = Digest "$run/size-dev.raw.json"
    information_dev_sha256 = Digest "$run/information-dev.raw.json"
    deployment = $false
}
$summary | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath "$run/summary.json" -Encoding utf8
& python -B -X utf8 'scripts/summarize_v4_grow_one_layer.py'
if ($LASTEXITCODE -ne 0) { throw 'Layer-growth comparison summary failed.' }
Write-Output "Completed fixed-data one-layer growth contrast: $run"
