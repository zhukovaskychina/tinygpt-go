param()
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root

function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function SaveJson($Value, [string]$Path) {
    if (Test-Path -LiteralPath $Path) { throw "Preserve existing artifact: $Path" }
    $Value | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $Path -Encoding utf8
}

$run = 'out/reasoning-expansion/minimal-fact-flip-eval-v1'
$diagnostic = 'data/reasoning-expansion/fact-flip-minimal-v1'
$train = 'data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl'
$persona = 'data/persona/rabbit.json'
$binary = 'out/reasoning-expansion/v4-answer-span-balance-v1/tinygpt.exe'
$expectedBinary = '49aba71a7c334058383654143275610a395a8c9c2dab18a74f42ae8bc4c0da2b'
$models = [ordered]@{
    'original-33' = 'out/reasoning-4k.json'
    'v4-step2000' = 'out/reasoning-expansion/v4-all-kinds-2000-step-v1/step002000.json'
    'paired-sampler' = 'out/reasoning-expansion/v4-counterfactual-pair-sampling-v1/treatment-step000500.json'
    'paired-ranking' = 'out/reasoning-expansion/v4-pair-ranking-treatment-v1/treatment-step000500.json'
}
$cases = [ordered]@{
    'size-direct' = "$diagnostic/size.direct.jsonl"
    'information-direct' = "$diagnostic/information.direct.jsonl"
}
if (Test-Path -LiteralPath $run) { throw "Preserve existing output: $run" }
if ((Digest $binary) -ne $expectedBinary) { throw 'Pinned Go binary changed.' }
foreach ($path in @($train, $persona) + @($models.Values) + @($cases.Values)) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing input: $path" }
}
New-Item -ItemType Directory -Path $run | Out-Null

$contract = [ordered]@{
    created_utc = [DateTime]::UtcNow.ToString('o')
    purpose = 'evaluate-only one-edge counterfactuals with byte-identical final query; no training, model mutation, runtime solver, or dataset selection'
    source_diagnostic_manifest_sha256 = Digest "$diagnostic/manifest.json"
    cases_sha256 = @{ size = Digest $cases['size-direct']; information = Digest $cases['information-direct'] }
    model_sha256 = @{}
    training_data_sha256 = Digest $train
    persona_sha256 = Digest $persona
    binary_sha256 = Digest $binary
    decode = 'proof format; deterministic greedy; maximum 64 generated tokens; strict answer scoring'
    original_test_opened = $true
    independent_benchmark = $false
    training_performed = $false
    deployment = $false
}
foreach ($name in $models.Keys) { $contract.model_sha256[$name] = Digest $models[$name] }
SaveJson $contract (Join-Path $run 'contract.json')

foreach ($modelName in $models.Keys) {
    foreach ($caseName in $cases.Keys) {
        $prefix = Join-Path $run "$modelName-$caseName"
        $arguments = [string[]]@(
            'eval-reasoning', '-model', $models[$modelName], '-cases', $cases[$caseName],
            '-training', $train, '-persona', $persona, '-answer-format', 'proof', '-tokens', '64',
            '-out', "$prefix.raw.json"
        )
        & $binary @arguments *> "$prefix.eval.log"
        if ($LASTEXITCODE -ne 0) { throw "Evaluation failed; inspect $prefix.eval.log" }
    }
}
& python -B -X utf8 'scripts/summarize_minimal_fact_flip_diagnostic.py'
if ($LASTEXITCODE -ne 0) { throw 'Minimal fact-flip metrics aggregation failed.' }
Write-Output "Completed evaluation-only minimal fact-flip diagnostic: $run"
