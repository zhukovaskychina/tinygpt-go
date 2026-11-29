$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }

$run = 'out/reasoning-expansion/v4-training-exposure-probe-v1'
$model1000 = 'out/reasoning-expansion/v4-lr003-1000step-v1/step001000.json'
$model2000 = 'out/reasoning-expansion/v4-lr003-2000step-v1/step002000.json'
$training = 'data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl'
$persona = 'data/persona/rabbit.json'
$baseline = 'out/reasoning-expansion/v4-lr003-1000step-v1/lr003-step1000-train.raw.json'
$binary = 'out/reasoning-expansion/v4-difficulty-curriculum-v1/tinygpt.exe'
$expected = @{
    $model1000 = '2ef26d0b57a586848c307bf68ab848bf968be8a2743017aee2a9484fdd38e08a'
    $model2000 = 'cd770759cc83c9a944ba1b3e4c1ac144c4707c34683f362c7a602cacf35c774b'
    $training = '8516d229fa7f39aeccaa15ace94e317c314818c4db8d4cece9f89d5cbcc44efd'
    $persona = '14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51'
    $baseline = '183c665729bd91deff6d75e1994d431a2c7106d3b11c2fbe07ce6faF88600a07'.ToLowerInvariant()
    $binary = '3b52e036a0b931abc03f483178ee66cd7cbc1a368ca3df1bcbf9c79be1dc5766'
}
foreach ($path in $expected.Keys) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing pinned artifact: $path" }
    if ((Digest $path) -ne $expected[$path]) { throw "Pinned artifact changed: $path" }
}
if (Test-Path -LiteralPath $run) { throw "Preserve existing probe output: $run" }
New-Item -ItemType Directory -Path $run | Out-Null
$contract = [ordered]@{
    schema = 'v4-training-exposure-probe-v1'
    created_utc = [DateTime]::UtcNow.ToString('o')
    question = 'Does continuing the same fixed training trajectory from 1000 to 2000 updates improve free-generation fit on the exact training rows, or mainly change class preference?'
    single_variable = 'Evaluation checkpoint step only; no new training, no data changes, same fixed train questions, decoding, answer format and token budget.'
    checkpoint_1000 = $model1000
    checkpoint_1000_sha256 = Digest $model1000
    checkpoint_2000 = $model2000
    checkpoint_2000_sha256 = Digest $model2000
    training_file = $training
    training_sha256 = Digest $training
    baseline_training_raw = $baseline
    baseline_training_raw_sha256 = Digest $baseline
    tokenizer_architecture = 'Same pinned checkpoint tokenizer, 3 layers, 64 dim, 4 heads, context 4096, vocab 649.'
    decode = 'Greedy proof generation, 64 token cap, same Go evaluator binary.'
    test_split_read = $false
    training_started = $false
    deployment = $false
}
$contract | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath "$run/contract.json" -Encoding utf8
& $binary eval-reasoning -model $model2000 -cases $training -training $training -persona $persona -answer-format proof -tokens 64 -out "$run/step2000-train.raw.json" *> "$run/eval.log"
if ($LASTEXITCODE -ne 0) { throw "Evaluation failed; preserve and inspect $run/eval.log" }
$summary = [ordered]@{
    contract_sha256 = Digest "$run/contract.json"
    eval_binary_sha256 = Digest $binary
    checkpoint_2000_sha256 = Digest $model2000
    baseline_raw_sha256 = Digest $baseline
    treatment_raw_sha256 = Digest "$run/step2000-train.raw.json"
    deployment = $false
}
$summary | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath "$run/summary.json" -Encoding utf8
& python -B -X utf8 'scripts/summarize_v4_training_exposure.py'
if ($LASTEXITCODE -ne 0) { throw 'Training exposure comparison summary failed.' }
Write-Output "Completed fixed-training-row exposure evaluation: $run"
