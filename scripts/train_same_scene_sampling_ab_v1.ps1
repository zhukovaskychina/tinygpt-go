$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $root
$go = 'C:\Users\zx187\go\go1.27.2\bin\go.exe'
$run = 'out/reasoning-expansion/same-scene-sampling-ab-v1'
$checkpoint = 'out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json'
$data = 'data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl'
$persona = 'data/reasoning-single-fact-semantic/v2/persona.json'
$cases = 'out/reasoning-expansion/rename-consistency-ab-v1/eval/cases.direct.jsonl'

function Get-Sha256([string] $Path) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

if (-not (Test-Path -LiteralPath $go)) { throw "Pinned Go SDK not found: $go" }
if (Test-Path -LiteralPath $run) { throw "Refusing to overwrite existing experiment output: $run" }
$expected = [ordered]@{
    'out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json' = 'c65474ca6d0e8622b267286e6d560a2dcd83bdd49b18738140214e3b74e87198'
    'data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl' = 'a1ff95e6889d8467be6ad99144edde7bd3cd42959338672d33c833d75b221bf6'
    'data/reasoning-single-fact-semantic/v2/persona.json' = '8dae5731fdfb71e57ea32a5ef701246f368c3659c3a8d72059a247d678f20888'
    'out/reasoning-expansion/rename-consistency-ab-v1/eval/cases.direct.jsonl' = '4de6e41430cad8924d1b6bceb66bedf92908e93e39408c009a92d73a496afeaa'
}
foreach ($path in $expected.Keys) {
    $actual = Get-Sha256 $path
    if ($actual -ne $expected[$path]) { throw "Frozen input changed: $path SHA256=$actual" }
}

$null = New-Item -ItemType Directory -Path $run
$binary = Join-Path $run 'tinygpt-same-scene-sampling-ab-v1.exe'
$sourceFiles = @('chat_cli.go', 'training_state.go', 'batch.go', 'dialog.go', 'training_state_test.go', 'chat_cli_test.go')
$sourceHashes = [ordered]@{}
foreach ($source in $sourceFiles) { $sourceHashes[$source] = Get-Sha256 $source }

$contract = [ordered]@{
    schema = 'same-scene-sampling-ab-v1'
    status = 'pre-registered; training not started'
    hypothesis = 'Within each minibatch, directly co-sampling yes/no/unknown examples from the same directed fact scene improves relation transfer over the existing matched rename-pair sampler.'
    manipulated_variable = 'training sampler only'
    fixed = [ordered]@{
        checkpoint = $checkpoint; checkpoint_sha256 = $expected[$checkpoint]
        data = $data; data_sha256 = $expected[$data]; rows = 1600
        persona = $persona; persona_sha256 = $expected[$persona]
        evaluation_cases = $cases; evaluation_cases_sha256 = $expected[$cases]; evaluation_rows = 42
        architecture = '3 layers / 64 dim / 4 heads / checkpoint tokenizer / context 4096'
        optimizer = 'fresh Adam in both arms'
        seed = 42; learning_rate = 0.0003; batch = 8; workers = 4; updates = 500
        target = 'same full-target answer cross entropy; default objective; no extra loss'
        loss_monitor_rows = 64
        decode = 'direct, greedy, full vocabulary, max 16 tokens, strict parser and normal stop required'
    }
    control = [ordered]@{ sampling_mode = 'rename-consistency-pair-balanced-v1'; rename_consistency_weight = 0.0; checkpoint = 'control.json'; log = 'control.log' }
    treatment = [ordered]@{ sampling_mode = 'same-scene-three-label-v1'; checkpoint = 'treatment.json'; log = 'treatment.log' }
    same_scene_contract = '40 directed FactScene keys; each has 1 是, 1 否, 38 无法确定; every treatment minibatch samples two distinct scenes and 4 rows per scene (one per label plus one extra).'
    equivalence_audit = 'docs/reasoning-same-scene-sampling-ab-v1.md'
    source_sha256 = $sourceHashes
    input_sha256 = $expected
    created_utc = [DateTime]::UtcNow.ToString('o')
}

# Record the pre-registration contract before building or training.
$contract | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $run 'contract.json') -Encoding utf8

& $go build -o $binary .
if ($LASTEXITCODE -ne 0) { throw "Isolated experiment build failed with exit code $LASTEXITCODE" }
$contract.binary = $binary.Replace($root + '\', '').Replace('\', '/')
$contract.binary_sha256 = Get-Sha256 $binary
$contract.status = 'pre-registered; binary built; training not started'
$contract | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $run 'contract.json') -Encoding utf8

$common = @(
    'train-chat', '-init', $checkpoint, '-tokenizer-from-init',
    '-data', $data, '-persona', $persona,
    '-dim', '64', '-layers', '3', '-batch', '8', '-workers', '4',
    '-lr', '0.0003', '-seed', '42', '-steps', '500',
    '-log-every', '100', '-save-every', '0', '-loss-samples', '64'
)
$arms = @(
    [ordered]@{ Name = 'control'; Sampler = '-sample-rename-consistency-pairs'; Extra = @('-rename-consistency-weight', '0'); Out = 'control.json'; Log = 'control.log' },
    [ordered]@{ Name = 'treatment'; Sampler = '-sample-same-scene-triplets'; Extra = @(); Out = 'treatment.json'; Log = 'treatment.log' }
)
foreach ($arm in $arms) {
    Write-Host "Starting $($arm.Name): sampler=$($arm.Sampler), 500 fixed updates"
    $arguments = @($common) + @($arm.Sampler) + @($arm.Extra) + @('-out', (Join-Path $run $arm.Out))
    & $binary @arguments 2>&1 | Tee-Object -FilePath (Join-Path $run $arm.Log)
    if ($LASTEXITCODE -ne 0) { throw "$($arm.Name) training failed with exit code $LASTEXITCODE" }
}

foreach ($arm in $arms) {
    $evalOut = Join-Path $run ("eval-" + $arm.Name + '.json')
    $arguments = @(
        'eval-reasoning', '-model', (Join-Path $run $arm.Out), '-cases', $cases,
        '-persona', $persona, '-training', $data, '-out', $evalOut,
        '-tokens', '16', '-answer-format', 'direct'
    )
    & $binary @arguments 2>&1 | Tee-Object -FilePath (Join-Path $run ("eval-" + $arm.Name + '.log'))
    if ($LASTEXITCODE -ne 0) { throw "$($arm.Name) evaluation failed with exit code $LASTEXITCODE" }
}

$controlTrace = Select-String -LiteralPath (Join-Path $run 'control.log') -Pattern '^sample_sequence_sha256=([0-9a-f]+)$' | ForEach-Object { $_.Matches[0].Groups[1].Value } | Select-Object -Last 1
$treatmentTrace = Select-String -LiteralPath (Join-Path $run 'treatment.log') -Pattern '^sample_sequence_sha256=([0-9a-f]+)$' | ForEach-Object { $_.Matches[0].Groups[1].Value } | Select-Object -Last 1
$result = [ordered]@{
    schema = 'same-scene-sampling-ab-v1-result'
    control_sampling_trace_sha256 = $controlTrace
    treatment_sampling_trace_sha256 = $treatmentTrace
    traces_match = [bool]($controlTrace -and $controlTrace -eq $treatmentTrace)
    control_checkpoint_sha256 = Get-Sha256 (Join-Path $run 'control.json')
    treatment_checkpoint_sha256 = Get-Sha256 (Join-Path $run 'treatment.json')
    completed_utc = [DateTime]::UtcNow.ToString('o')
}
$result | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $run 'training-result.json') -Encoding utf8
$contract.status = 'training and fixed evaluation complete'
$contract | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $run 'contract.json') -Encoding utf8
Write-Host "Fixed A/B complete. Control trace=$controlTrace; treatment trace=$treatmentTrace"
