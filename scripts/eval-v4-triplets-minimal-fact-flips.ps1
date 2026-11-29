param()
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function SaveJson($Value, [string]$Path) {
    if (Test-Path -LiteralPath $Path) { throw "Preserve existing artifact: $Path" }
    $Value | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $Path -Encoding utf8
}
$run = 'out/reasoning-expansion/v4-triplet-minimal-fact-flip-v1'
$source = 'data/reasoning-expansion/fact-flip-minimal-v1'
$train = 'data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl'
$persona = 'data/persona/rabbit.json'
$binary = 'out/reasoning-expansion/v4-counterfactual-triplets-v1/tinygpt.exe'
$models = [ordered]@{
    'uniform-step1000' = 'out/reasoning-expansion/v4-lr003-1000step-v1/step001000.json'
    'triplet-step1000' = 'out/reasoning-expansion/v4-counterfactual-triplets-v1/step001000.json'
}
$cases = [ordered]@{
    'size-direct' = "$source/size.direct.jsonl"
    'information-direct' = "$source/information.direct.jsonl"
}
$expected = @{
    $binary = 'dd4b77475590911f8d7b34e91b0af6fc510a88d1d84bb8023b097622b0de7a40'
    $train = '8516d229fa7f39aeccaa15ace94e317c314818c4db8d4cece9f89d5cbcc44efd'
    $persona = '14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51'
    "$source/manifest.json" = 'c65713cd3d2c7b38c81f535297d61f22e15c2b9d811904d1aec9116281095048'
    $cases['size-direct'] = 'd34f999600a8270fbd997ca96f0106ce638569679a8341801a1736b96ad93996'
    $cases['information-direct'] = '900acb901151a9edd5f8ca1379d34af7f569fec7f6b97382f3b719c8a21940e3'
    $models['uniform-step1000'] = '2ef26d0b57a586848c307bf68ab848bf968be8a2743017aee2a9484fdd38e08a'
    $models['triplet-step1000'] = '5c8f8de96e27e4d7a4f97f791b515491970e10087648e210dbbee9992d316f49'
}
foreach ($path in $expected.Keys) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing pinned input: $path" }
    if ((Digest $path) -ne $expected[$path]) { throw "Pinned input changed: $path" }
}
if (Test-Path -LiteralPath $run) { throw "Preserve existing output: $run" }
New-Item -ItemType Directory -Path $run | Out-Null
$contract = [ordered]@{
    schema = 'v4-triplet-minimal-fact-flip-diagnostic-v1'
    created_utc = [DateTime]::UtcNow.ToString('o')
    purpose = 'diagnostic only: compare the fixed uniform and query-triplet checkpoints on same-question one-edge fact flips'
    intervention = 'evaluation only; no training, no model changes, no test split read during this run'
    minimal_pair_definition = 'size: byte-identical final query with one relation statement changed; information: fixed one-place-per-person rule and query with one location statement changed across yes/no/unknown variants'
    source_manifest = "$source/manifest.json"
    source_manifest_sha256 = Digest "$source/manifest.json"
    cases_sha256 = @{ size = Digest $cases['size-direct']; information = Digest $cases['information-direct'] }
    training_sha256 = Digest $train
    persona_sha256 = Digest $persona
    evaluation_binary_sha256 = Digest $binary
    model_sha256 = @{}
    decode = 'proof output, deterministic greedy, 64 generated token cap, same Go evaluator for both models'
    source_cases_previously_opened = $true
    blind_benchmark = $false
    deployment = $false
}
foreach ($modelName in $models.Keys) { $contract.model_sha256[$modelName] = Digest $models[$modelName] }
SaveJson $contract (Join-Path $run 'contract.json')
foreach ($modelName in $models.Keys) {
    foreach ($task in $cases.Keys) {
        $name = "$modelName-$task"
        $arguments = [string[]]@(
            'eval-reasoning', '-model', $models[$modelName], '-cases', $cases[$task],
            '-training', $train, '-persona', $persona, '-answer-format', 'proof', '-tokens', '64',
            '-out', "$run/$name.raw.json"
        )
        & $binary @arguments *> "$run/$name.eval.log"
        if ($LASTEXITCODE -ne 0) { throw "Evaluation failed: $name; inspect $run/$name.eval.log" }
    }
}
& python -B -X utf8 'scripts/summarize_v4_triplet_minimal_fact_flips.py'
if ($LASTEXITCODE -ne 0) { throw 'Minimal fact-flip comparison aggregation failed.' }
Write-Output "Completed diagnostic-only same-query fact-flip evaluation: $run"
