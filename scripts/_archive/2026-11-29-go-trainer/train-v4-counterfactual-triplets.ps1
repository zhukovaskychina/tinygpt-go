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
$run = 'out/reasoning-expansion/v4-counterfactual-triplets-v1'
$init = 'out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json'
$control = 'out/reasoning-expansion/v4-lr003-1000step-v1/step001000.json'
$training = 'data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl'
$persona = 'data/persona/rabbit.json'
$sizeDev = 'data/reasoning-expansion/v4-all-kinds-v2/size-dev.proof.jsonl'
$infoDev = 'data/reasoning-expansion/v4-all-kinds-v2/information-dev.proof.jsonl'
$go = 'C:/Users/zx187/go/go1.27.2/bin/go.exe'
$expected = @{
    $init = 'f298e0bd42b182072d40a2edef5633bf4d2c3bffead129cb2f594b5f800a5d6b'
    $control = '2ef26d0b57a586848c307bf68ab848bf968be8a2743017aee2a9484fdd38e08a'
    $training = '8516d229fa7f39aeccaa15ace94e317c314818c4db8d4cece9f89d5cbcc44efd'
    $persona = '14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51'
    $sizeDev = 'cf033e27d574c9d004577d2af78103b549e667d4ef5f69c4f75b0eb18480a442'
    $infoDev = '62d86f29c5443406368088527554516da01f528b796af69403fa2a468f0e02d4'
}
foreach ($path in $expected.Keys) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing pinned artifact: $path" }
    if ((Digest $path) -ne $expected[$path]) { throw "Pinned artifact changed: $path" }
}
if (Test-Path -LiteralPath $run) { throw "Preserve existing output: $run" }
New-Item -ItemType Directory -Path $run | Out-Null
$binary = "$run/tinygpt.exe"
& $go build -o $binary .
if ($LASTEXITCODE -ne 0) { throw 'Go build failed.' }
$contract = [ordered]@{
    schema = 'v4-counterfactual-triplets-v1'
    created_utc = [DateTime]::UtcNow.ToString('o')
    question = 'With the exact v4 checkpoint/data/objective and optimizer settings held fixed, does ensuring each update contains one complete same-final-query three-label triplet per task improve development-set counterfactual reasoning?'
    single_variable = 'Training batch composition only: two same-query three-label triplets (one per task) plus one ordinary uniform row per task. All other settings pinned to the matched uniform-sampler 1000-step run.'
    pairing_unit = 'Exact final query string only. Rows may come from different fact-group scenes. This is query-wording-balanced exposure, not a minimal-pair experiment changing one fact in the same scene; the fixed v4 training set contains zero same-group same-query complete three-label groups.'
    initial_checkpoint = $init
    initial_checkpoint_sha256 = Digest $init
    matched_uniform_control_checkpoint = $control
    matched_uniform_control_sha256 = Digest $control
    training_file = $training
    training_sha256 = Digest $training
    persona = $persona
    persona_sha256 = Digest $persona
    size_dev = $sizeDev
    size_dev_sha256 = Digest $sizeDev
    information_dev = $infoDev
    information_dev_sha256 = Digest $infoDev
    architecture = '3 layers / 64 dim / 4 heads / 649 vocabulary / context 4096'
    optimizer = 'fresh Adam; same as matched control'
    seed = 42
    total_updates = 1000
    batch = 8
    workers = 4
    learning_rate = 0.0003
    sampler = 'one exact-same-final-query 是/否/无法确定 triplet per task category plus one ordinary uniform row per task; selected rows can be from different fact-group scenes; deterministic seed42'
    target = 'same generic proof target; no loss/format changes'
    evaluation = 'fixed size and information development sets only; no opened-test tuning'
    training_binary_sha256 = Digest $binary
    runtime_solver = $false
    deployment = $false
}
SaveJson $contract (Join-Path $run 'contract.json')
$argsTrain = [string[]]@(
    'train-chat', '-data', $training, '-persona', $persona, '-init', $init, '-tokenizer-from-init',
    '-dim', '64', '-layers', '3', '-batch', '8', '-workers', '4', '-lr', '0.0003', '-seed', '42',
    '-steps', '1000', '-log-every', '100', '-save-every', '1000', '-loss-samples', '96',
    '-final-answer-weight', '1', '-decision-loss-share', '0', '-sample-counterfactual-triplets',
    '-out', "$run/step001000.json"
)
Run 'counterfactual-triplet sampler training' $argsTrain (Join-Path $run 'train.log')
Evaluate $control 'uniform-control-step1000-size-dev' $sizeDev
Evaluate $control 'uniform-control-step1000-information-dev' $infoDev
Evaluate "$run/step001000.json" 'triplet-step1000-size-dev' $sizeDev
Evaluate "$run/step001000.json" 'triplet-step1000-information-dev' $infoDev
$summary = [ordered]@{
    schema = 'v4-counterfactual-triplets-dev-only-v1'
    contract_sha256 = Digest (Join-Path $run 'contract.json')
    checkpoint_sha256 = Digest "$run/step001000.json"
    raw_sha256 = @{
        size_dev = Digest "$run/triplet-step1000-size-dev.raw.json"
        information_dev = Digest "$run/triplet-step1000-information-dev.raw.json"
    }
    deployment = $false
}
SaveJson $summary (Join-Path $run 'summary.json')
Write-Output "Completed fixed-data counterfactual-triplet contrast: $run"
