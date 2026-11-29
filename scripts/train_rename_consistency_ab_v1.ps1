$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $root
$go = 'C:\Users\zx187\.cache\codex-runtimes\go1.27.0\bin\go.exe'
$binary = Join-Path $root 'out/tinygpt-renameconsistency.exe'
$checkpoint = 'out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json'
$data = 'data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl'
$persona = 'data/reasoning-single-fact-semantic/v2/persona.json'
$output = 'out/reasoning-expansion/rename-consistency-ab-v1'
$contractPath = Join-Path $output 'contract.json'

function Get-Sha256([string] $Path) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

if (Test-Path -LiteralPath $output) {
    throw "Preserving existing experiment outputs; choose no new path silently: $output"
}
$expected = @{
	'out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json' = 'c65474ca6d0e8622b267286e6d560a2dcd83bdd49b18738140214e3b74e87198'
	'data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl' = 'a1ff95e6889d8467be6ad99144edde7bd3cd42959338672d33c833d75b221bf6'
	'data/reasoning-single-fact-semantic/v2/persona.json' = '8dae5731fdfb71e57ea32a5ef701246f368c3659c3a8d72059a247d678f20888'
}
foreach ($path in $expected.Keys) {
    $actual = Get-Sha256 $path
    if ($actual -ne $expected[$path]) { throw "Frozen input changed: $path SHA256=$actual" }
}
if (-not (Test-Path -LiteralPath $binary)) { throw "Build the experiment binary first: $binary" }

$null = New-Item -ItemType Directory -Path $output
$sourceFiles = @('chat_cli.go', 'batch.go', 'rename_consistency.go', 'rename_consistency_test.go', 'dialog.go')
$contract = [ordered]@{
    schema = 'rename-consistency-ab-v1'
    status = 'pre-registered; training has not begun'
    checkpoint = $checkpoint
    checkpoint_sha256 = Get-Sha256 $checkpoint
    data = $data
    data_sha256 = Get-Sha256 $data
    persona = $persona
    persona_sha256 = Get-Sha256 $persona
    eval_manifest = 'data/reasoning-diagnostics/rename-consistency-ab-v1/manifest.json'
    eval_manifest_sha256 = Get-Sha256 'data/reasoning-diagnostics/rename-consistency-ab-v1/manifest.json'
    architecture = '3 layers / 64 dim / 4 heads / vocab embedded in checkpoint / context 4096'
    optimizer = 'fresh Adam in both arms'
    seed = 42
    learning_rate = 0.0003
    batch = 8
    workers = 4
    updates = 500
    sampling_mode = 'rename-consistency-pair-balanced-v1'
    expected_pair_counts = @{ 'size-label-是' = 20; 'size-label-否' = 20; 'size-label-无法确定' = 734 }
    control = @{ lambda = 0.0; output = 'control-lambda0.json'; log = 'control.log' }
    treatment = @{ lambda = 0.1; output = 'treatment-lambda0.1.json'; log = 'treatment.log' }
    objective = 'mean full-target CE per example + lambda * mean Jeffreys KL over matched pairs, full-vocab next-token at first answer value; no stop-gradient'
    binary_sha256 = Get-Sha256 $binary
    source_sha256 = @{}
    created_utc = [DateTime]::UtcNow.ToString('o')
}
foreach ($path in $sourceFiles) { $contract.source_sha256[$path] = Get-Sha256 $path }
$contract | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $contractPath -Encoding utf8

$common = @(
    'train-chat', '-init', $checkpoint, '-tokenizer-from-init',
    '-data', $data, '-persona', $persona,
    '-dim', '64', '-layers', '3', '-batch', '8', '-workers', '4',
    '-lr', '0.0003', '-seed', '42', '-steps', '500',
    '-log-every', '100', '-save-every', '0',
    '-sample-rename-consistency-pairs'
)

foreach ($arm in @(
    @{ Name = 'control'; Weight = '0'; Out = 'control-lambda0.json'; Log = 'control.log' },
    @{ Name = 'treatment'; Weight = '0.1'; Out = 'treatment-lambda0.1.json'; Log = 'treatment.log' }
)) {
    $log = Join-Path $output $arm.Log
    Write-Host "Starting $($arm.Name): lambda=$($arm.Weight), fixed 500 updates"
    & $binary @common '-rename-consistency-weight' $arm.Weight '-out' (Join-Path $output $arm.Out) 2>&1 | Tee-Object -FilePath $log
    if ($LASTEXITCODE -ne 0) { throw "$($arm.Name) training failed with exit code $LASTEXITCODE" }
}

$controlTrace = Select-String -LiteralPath (Join-Path $output 'control.log') -Pattern '^sample_sequence_sha256=([0-9a-f]+)$' | ForEach-Object { $_.Matches[0].Groups[1].Value } | Select-Object -Last 1
$treatmentTrace = Select-String -LiteralPath (Join-Path $output 'treatment.log') -Pattern '^sample_sequence_sha256=([0-9a-f]+)$' | ForEach-Object { $_.Matches[0].Groups[1].Value } | Select-Object -Last 1
if (-not $controlTrace -or $controlTrace -ne $treatmentTrace) { throw "Sampling trace mismatch: control=$controlTrace treatment=$treatmentTrace" }
$result = [ordered]@{
    schema = 'rename-consistency-ab-v1-result'
    control_sampling_trace_sha256 = $controlTrace
    treatment_sampling_trace_sha256 = $treatmentTrace
    traces_match = $true
    control_checkpoint_sha256 = Get-Sha256 (Join-Path $output 'control-lambda0.json')
    treatment_checkpoint_sha256 = Get-Sha256 (Join-Path $output 'treatment-lambda0.1.json')
    completed_utc = [DateTime]::UtcNow.ToString('o')
}
$result | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $output 'training-result.json') -Encoding utf8
Write-Host "Matched A/B training complete. Sampling trace SHA256=$controlTrace"
