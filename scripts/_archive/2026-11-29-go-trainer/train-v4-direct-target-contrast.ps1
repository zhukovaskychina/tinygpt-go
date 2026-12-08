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
        'eval-reasoning', '-model', "$run/step001000.json", '-cases', $Cases,
        '-training', $training, '-persona', $persona, '-answer-format', 'direct', '-tokens', '32',
        '-out', "$run/$Name.raw.json"
    ) "$run/$Name.eval.log"
}

$run = 'out/reasoning-expansion/v4-direct-target-contrast-v1'
$dataDir = 'data/reasoning-expansion/v4-direct-target-contrast-v1'
$init = 'out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json'
$proofControl = 'out/reasoning-expansion/v4-lr003-1000step-v1/step001000.json'
$source = 'data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl'
$training = "$dataDir/combined-train.direct.jsonl"
$persona = 'data/persona/rabbit.json'
$dataRoot = 'data/reasoning-expansion/v4-all-kinds-v2'
$sizeDev = "$dataRoot/size-dev.direct.jsonl"
$infoDev = "$dataRoot/information-dev.direct.jsonl"
$binary = 'out/reasoning-expansion/v4-answer-span-balance-v1/tinygpt.exe'
$expected = @{
    $init = 'f298e0bd42b182072d40a2edef5633bf4d2c3bffead129cb2f594b5f800a5d6b'
    $proofControl = '2ef26d0b57a586848c307bf68ab848bf968be8a2743017aee2a9484fdd38e08a'
    $source = '8516d229fa7f39aeccaa15ace94e317c314818c4db8d4cece9f89d5cbcc44efd'
    $persona = '14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51'
    $sizeDev = 'bd0f6278c987a533119179cc28f5254428d71ce83d2d44f2b412ea942eb9dc6c'
    $infoDev = '4b1592495be314125e66b8790f15b35fa709643783b5f8e18d4b74be57e515e3'
    $binary = '49aba71a7c334058383654143275610a395a8c9c2dab18a74f42ae8bc4c0da2b'
}
foreach ($path in $expected.Keys) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing pinned artifact: $path" }
    if ((Digest $path) -ne $expected[$path]) { throw "Pinned artifact changed: $path" }
}
if (Test-Path -LiteralPath $run) { throw "Preserve existing output: $run" }
New-Item -ItemType Directory -Path $run | Out-Null

$dataAuditPath = "$dataDir/data-audit.json"
if (-not (Test-Path -LiteralPath $training) -or -not (Test-Path -LiteralPath $dataAuditPath)) {
    & python -B -X utf8 'scripts/prepare_v4_direct_target_contrast.py' *> "$run/data-prepare.log"
    if ($LASTEXITCODE -ne 0) { throw 'Direct-target data derivation/audit failed.' }
} else {
    "Reused existing derived data after SHA and structural audit." | Set-Content -LiteralPath "$run/data-prepare.log" -Encoding utf8
}
$dataAudit = Get-Content -LiteralPath $dataAuditPath -Raw | ConvertFrom-Json
if ($dataAudit.source_sha256 -ne $expected[$source] -or $dataAudit.rows -ne 4032 -or -not $dataAudit.only_assistant_target_changed -or (Digest $training) -ne $dataAudit.derived_sha256) {
    throw 'Derived training view failed its pinned single-target transformation contract.'
}

$contract = [ordered]@{
    created_utc = [DateTime]::UtcNow.ToString('o')
    question = 'Does the long generic proof target itself impede learning the fact-to-label mapping on fixed prompts and labels?'
    single_variable = 'assistant target only: generic proof+answer changed to concise answer-only; all 4032 rows, questions, labels, metadata, order, init, optimizer configuration and sampler stay fixed'
    initial_checkpoint = $init
    initial_checkpoint_sha256 = Digest $init
    matched_proof_checkpoint = $proofControl
    matched_proof_checkpoint_sha256 = Digest $proofControl
    source_training_file = $source
    source_training_sha256 = Digest $source
    treatment_training_file = $training
    treatment_training_sha256 = Digest $training
    data_audit_sha256 = Digest $dataAuditPath
    architecture = '3 layers / 64 dim / 4 heads / 649 vocabulary / context 4096'
    optimizer = 'fresh Adam initialized once; same implementation as proof control'
    seed = 42
    total_updates = 1000
    snapshot_updates = @(500, 1000)
    batch = 8
    workers = 4
    learning_rate = 0.0003
    decision_loss_share = 0
    sampler = 'uniform task-category then uniform row; same seed and row order algorithm'
    decoding = 'greedy; direct answer parser; max 32 tokens'
    evaluation = 'fixed development sets only; no opened test'
    binary_sha256 = Digest $binary
    runtime_solver = $false
    deployment = $false
}
SaveJson $contract (Join-Path $run 'contract.json')
$trainArgs = [string[]]@(
    'train-chat', '-data', $training, '-persona', $persona, '-init', $init, '-tokenizer-from-init',
    '-dim', '64', '-layers', '3', '-batch', '8', '-workers', '4', '-lr', '0.0003', '-seed', '42',
    '-steps', '1000', '-log-every', '100', '-save-every', '500', '-loss-samples', '96',
    '-final-answer-weight', '1', '-decision-loss-share', '0', '-out', "$run/step001000.json"
)
Run 'fixed-data direct-target 1000-update trajectory' $trainArgs (Join-Path $run 'train.log')

Evaluate 'size-dev' $sizeDev
Evaluate 'information-dev' $infoDev
Run 'eval direct-target training fit' @(
    'eval-reasoning', '-model', "$run/step001000.json", '-cases', $training,
    '-training', $training, '-persona', $persona, '-answer-format', 'direct', '-tokens', '32',
    '-out', "$run/train.raw.json"
) "$run/train.eval.log"
$summary = [ordered]@{
    schema = 'v4-direct-target-single-variable-v1'
    contract_sha256 = Digest (Join-Path $run 'contract.json')
    data_audit_sha256 = Digest $dataAuditPath
    treatment_checkpoint_sha256 = Digest "$run/step001000.json"
    proof_control_checkpoint_sha256 = Digest $proofControl
    raw_sha256 = @{
        'size-dev' = Digest "$run/size-dev.raw.json"
        'information-dev' = Digest "$run/information-dev.raw.json"
        'train' = Digest "$run/train.raw.json"
    }
    deployment = $false
}
SaveJson $summary (Join-Path $run 'summary.json')
& python -B -X utf8 'scripts/summarize_v4_direct_target_contrast.py'
if ($LASTEXITCODE -ne 0) { throw 'Direct-target evaluation aggregation failed.' }
Write-Output "Completed fixed-data proof-vs-direct-target contrast: $run"
