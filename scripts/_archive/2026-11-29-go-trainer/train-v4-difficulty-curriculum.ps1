param()
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
Set-Location -LiteralPath $root
function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function Run([string]$Name, [string[]]$Arguments, [string]$Log) {
    & $binary @Arguments *> $Log
    if ($LASTEXITCODE -ne 0) { throw "$Name failed; preserve and inspect $Log" }
}

$run = 'out/reasoning-expansion/v4-difficulty-curriculum-v1'
$init = 'out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json'
$control = 'out/reasoning-expansion/v4-lr003-1000step-v1/step001000.json'
$training = 'data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl'
$persona = 'data/persona/rabbit.json'
$sizeDev = 'data/reasoning-expansion/v4-all-kinds-v2/size-dev.proof.jsonl'
$infoDev = 'data/reasoning-expansion/v4-all-kinds-v2/information-dev.proof.jsonl'
$oldBinary = 'out/reasoning-expansion/v4-answer-span-balance-v1/tinygpt.exe'
$expected = @{
    $init = 'f298e0bd42b182072d40a2edef5633bf4d2c3bffead129cb2f594b5f800a5d6b'
    $control = '2ef26d0b57a586848c307bf68ab848bf968be8a2743017aee2a9484fdd38e08a'
    $training = '8516d229fa7f39aeccaa15ace94e317c314818c4db8d4cece9f89d5cbcc44efd'
    $persona = '14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51'
    $sizeDev = 'cf033e27d574c9d004577d2af78103b549e667d4ef5f69c4f75b0eb18480a442'
    $infoDev = '62d86f29c5443406368088527554516da01f528b796af69403fa2a468f0e02d4'
    $oldBinary = '49aba71a7c334058383654143275610a395a8c9c2dab18a74f42ae8bc4c0da2b'
}
foreach ($path in $expected.Keys) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing pinned artifact: $path" }
    if ((Digest $path) -ne $expected[$path]) { throw "Pinned artifact changed: $path" }
}
if (Test-Path -LiteralPath $run) { throw "Preserve existing experiment output: $run" }
New-Item -ItemType Directory -Path $run | Out-Null
$binary = "$run/tinygpt.exe"
& 'C:\Users\zx187\go\go1.27.2\bin\go.exe' build -o $binary .
if ($LASTEXITCODE -ne 0) { throw 'Build of the curriculum-only CLI failed.' }

$contract = [ordered]@{
    schema = 'v4-difficulty-curriculum-v1'
    created_utc = [DateTime]::UtcNow.ToString('o')
    hypothesis = 'The fixed proof target and fixed data are learnable, but presenting four difficulty groups in a staged order may help the model compose the same evidence-to-answer mapping.'
    single_variable = 'Only training row order/sampler changes: uniform task-category then any row becomes four equal-duration difficulty stages basic -> two -> three -> variation.'
    initialization = $init
    initialization_sha256 = Digest $init
    matched_control = $control
    matched_control_sha256 = Digest $control
    training_file = $training
    training_sha256 = Digest $training
    training_rows_by_category_difficulty = 'size and information each have 504 rows at each of basic/two/three/variation (168 per answer label in each cell).'
    data_persona_and_vocab = 'Fixed source rows, persona, checkpoint tokenizer, 3 layers, 64 dimensions, 4 heads, 649 vocabulary, context 4096.'
    seed = 42
    updates = 1000
    batch = 8
    workers = 4
    learning_rate = 0.0003
    optimizer = 'Fresh Adam, as in the matched control; no saved/resumed state.'
    expected_exposure = 'Each 250-update block selects one difficulty, samples both task categories uniformly per row; expected 1000 rows/category/difficulty over 1000 updates, matching uniform sampler expectation. Real draws are logged only by seed/code contract, not claimed equal ex-post.'
    target = 'Original generic proof target; no prompt, output format, loss, corpus, vocabulary, or architecture change.'
    evaluation = 'The same previously opened fixed dev files; greedy proof, 64-token cap. Test split is not read.'
    deployment = $false
}
$contract | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath "$run/contract.json" -Encoding utf8

$trainArgs = [string[]]@(
    'train-chat', '-data', $training, '-persona', $persona, '-init', $init, '-tokenizer-from-init',
    '-dim', '64', '-layers', '3', '-batch', '8', '-workers', '4', '-lr', '0.0003', '-seed', '42',
    '-steps', '1000', '-log-every', '100', '-save-every', '500', '-loss-samples', '96',
    '-final-answer-weight', '1', '-decision-loss-share', '0', '-curriculum-by-difficulty', '-out', "$run/step001000.json"
)
Run 'fixed-data difficulty-order contrast training' $trainArgs "$run/train.log"
foreach ($task in @(@{ Name = 'size'; Cases = $sizeDev }, @{ Name = 'information'; Cases = $infoDev })) {
    Run "eval $($task.Name)" @(
        'eval-reasoning', '-model', "$run/step001000.json", '-cases', $task.Cases,
        '-training', $training, '-persona', $persona, '-answer-format', 'proof', '-tokens', '64',
        '-out', "$run/$($task.Name)-dev.raw.json"
    ) "$run/$($task.Name)-dev.eval.log"
}
Run 'eval fixed training rows' @(
    'eval-reasoning', '-model', "$run/step001000.json", '-cases', $training,
    '-training', $training, '-persona', $persona, '-answer-format', 'proof', '-tokens', '64',
    '-out', "$run/train.raw.json"
) "$run/train.eval.log"
$summary = [ordered]@{
    schema = 'v4-difficulty-curriculum-run-v1'
    contract_sha256 = Digest "$run/contract.json"
    source_binary_sha256 = Digest $binary
    checkpoint_sha256 = Digest "$run/step001000.json"
    size_dev_sha256 = Digest "$run/size-dev.raw.json"
    information_dev_sha256 = Digest "$run/information-dev.raw.json"
    train_sha256 = Digest "$run/train.raw.json"
    deployment = $false
}
$summary | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath "$run/summary.json" -Encoding utf8
& python -B -X utf8 'scripts/summarize_v4_difficulty_curriculum.py'
if ($LASTEXITCODE -ne 0) { throw 'Difficulty curriculum comparison summary failed.' }
Write-Output "Completed fixed-data difficulty-order contrast: $run"
