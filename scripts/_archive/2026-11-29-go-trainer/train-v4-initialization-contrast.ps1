param()
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
Set-Location -LiteralPath $projectRoot
function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function SaveJson($Value, [string]$Path) {
    if (Test-Path -LiteralPath $Path) { throw "Preserving existing artifact: $Path" }
    $Value | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $Path -Encoding utf8
}
function StoreJson($Value, [string]$Path) {
    $Value | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $Path -Encoding utf8
}

$binary = 'out/tinygpt-v3-loss.exe'
$data = 'data/reasoning-expansion/v4-all-kinds-v2'
$train = "$data/combined-train.proof.jsonl"
$vocab = "$data/vocabulary.txt"
$dataManifest = "$data/manifest.json"
$mergeManifest = "$data/combined-train-manifest.json"
$persona = 'data/persona/rabbit.json'
$warmStart = 'out/reasoning-4k.json'
$knownWarm = 'out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json'
$out = 'out/reasoning-expansion/v4-initialization-contrast-v1'
$expected = @{
    $binary = 'c7a13719102ad0cfffd3ee281bbe47bb78b23b5c69d0543cc16050d6fd578cd5'
    $train = '8516d229fa7f39aeccaa15ace94e317c314818c4db8d4cece9f89d5cbcc44efd'
    $warmStart = '3f1f869504750bdf11b2601f4049ca21ae21dffbc2ac847b6367670715c157dc'
    $knownWarm = 'f298e0bd42b182072d40a2edef5633bf4d2c3bffead129cb2f594b5f800a5d6b'
    "$data/vocabulary.txt" = '8588536caeaae5260cab404d7afa1247d5ac08de01f908590646d767bb139e58'
    $dataManifest = 'c143b58b3d7bdc6dc93e710aa5c1d2a0633d0256f0ccd4145cd2f2541d8573d8'
    $mergeManifest = '4e041447c9870f7ba87a6cd126ccf1c6bd8ba760ec957300f593075a728e90b6'
    $persona = '14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51'
}
foreach ($path in $expected.Keys) {
    if (-not (Test-Path -LiteralPath $path) -or (Digest $path) -ne $expected[$path]) { throw "Pinned input changed: $path" }
}
if (Test-Path -LiteralPath $out) { throw "Preserving existing experiment: $out" }
$merge = Get-Content -LiteralPath $mergeManifest -Raw -Encoding utf8 | ConvertFrom-Json
if ($merge.output.rows -ne 4032 -or $merge.output.sha256 -ne (Digest $train)) { throw 'Frozen training manifest mismatch.' }
$v4 = Get-Content -LiteralPath 'out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json' -Raw -Encoding utf8 | ConvertFrom-Json
$base = Get-Content -LiteralPath $warmStart -Raw -Encoding utf8 | ConvertFrom-Json
if ($v4.config.vocab_size -ne 649 -or $v4.config.context -ne 4096 -or $v4.config.dim -ne 64 -or $v4.config.layers -ne 3 -or $v4.config.heads -ne 4 -or
    $base.config.vocab_size -ne 649 -or $base.vocabulary -ne (Get-Content -LiteralPath $vocab -Raw -Encoding utf8)) {
    throw 'Tokenizer or architecture does not match the fixed comparison.'
}

[void][IO.Directory]::CreateDirectory($out)
$binaryHash = Digest $binary
$record = [ordered]@{
    status = 'running'
    question = 'With the exact v4 data, architecture, tokenizer, optimizer, sampler, seed, and update budget fixed, does random initialization learn the task better than the original reasoning checkpoint?'
    intervention = 'initialization weights only: random NewGPT(seed=42) versus the pinned original checkpoint; both use a fresh Adam optimizer'
    started_utc = [DateTime]::UtcNow.ToString('o')
    data = $train; data_sha256 = Digest $train; rows = 4032
    data_manifest_sha256 = Digest $dataManifest; combined_manifest_sha256 = Digest $mergeManifest
    vocabulary = $vocab; vocabulary_sha256 = Digest $vocab
    persona = $persona; persona_sha256 = Digest $persona
    binary = $binary; binary_sha256 = $binaryHash
    architecture = '3 layers / 64 dim / 4 heads / vocabulary 649 / context 4096'
    seed = 42; updates = 500; batch = 8; workers = 4; learning_rate = 0.0008
    fresh_adam = $true; target = 'generic proof'; decision_loss_share = 0; final_answer_weight = 1
    warm_start = $warmStart; warm_start_sha256 = Digest $warmStart
    random_arm = 'no -init flag; -vocab pinned v4 inventory'
    warm_arm_checkpoint = $knownWarm; warm_arm_sha256 = Digest $knownWarm
    scoring = 'same opened v4 dev only; proof strict parser; diagnostic, no model selection and not blind'
    sealed_test_opened = $false; deployment = $false
    arms = @()
}
SaveJson $record "$out/contract.json"
$env:GOMAXPROCS = '8'; $env:GOGC = '200'
$randomModel = "$out/random-step500.json"
$randomArgs = [string[]]@('train-chat','-data',$train,'-vocab',$vocab,'-persona',$persona,'-dim','64','-layers','3','-batch','8','-workers','4','-lr','0.0008','-seed','42','-steps','500','-log-every','100','-save-every','500','-loss-samples','96','-final-answer-weight','1','-decision-loss-share','0','-save-state','-out',$randomModel)
& $binary @randomArgs 2>&1 | Tee-Object -FilePath "$out/random-train.log"
if ($LASTEXITCODE -ne 0) { throw 'Random initialization training failed.' }
$statePath = "$randomModel.adam.json"
if (-not (Test-Path $statePath)) { throw 'Random arm did not save its optimizer state.' }
$state = Get-Content -LiteralPath $statePath -Raw -Encoding utf8 | ConvertFrom-Json
if ($state.payload.step -ne 500 -or $state.payload.lr -ne 0.0008 -or $state.payload.batch -ne 8 -or $state.payload.seed -ne 42 -or $state.payload.dataset_sha256 -ne (Digest $train)) {
    throw 'Random arm training/optimizer state failed verification.'
}

foreach ($task in @('size','information')) {
    $dev = "$data/$task-dev.proof.jsonl"
    $devExpectedHash = if ($task -eq 'size') { 'cf033e27d574c9d004577d2af78103b549e667d4ef5f69c4f75b0eb18480a442' } else { '62d86f29c5443406368088527554516da01f528b796af69403fa2a468f0e02d4' }
    if ((Digest $dev) -ne $devExpectedHash) { throw "Frozen development data changed: $task" }
    $known = if ($task -eq 'size') { 384 } else { 384 }
    foreach ($arm in @(@('warm', $knownWarm), @('random', $randomModel))) {
        $label = $arm[0]; $model = $arm[1]
        $report = "$out/$task-$label-dev.json"
        & $binary eval-reasoning -model $model -cases $dev -training $train -persona $persona -answer-format proof -tokens 64 -out $report 2>&1 | Tee-Object -FilePath ($report + '.log')
        if ($LASTEXITCODE -ne 0) { throw "Evaluation failed for $task/$label" }
        $raw = Get-Content -LiteralPath $report -Raw -Encoding utf8 | ConvertFrom-Json
        if ($raw.results.Count -ne $known -or $raw.answer_format -ne 'proof' -or $raw.random_baseline) { throw "Incomplete evaluation for $task/$label" }
        $correct = 0; $format = 0; $stopped = 0
        foreach ($result in $raw.results) { if ($result.correct) { $correct++ }; if (-not $result.error) { $format++ }; if ($result.stop_reason -eq 'stop') { $stopped++ } }
        $record.arms += [pscustomobject]@{task=$task;arm=$label;model=$model;model_sha256=(Digest $model);dev=$dev;dev_sha256=(Digest $dev);correct=$correct;rows=$known;format=$format;normal_stop=$stopped;report=$report;report_sha256=(Digest $report)}
        StoreJson $record "$out/contract.json"
    }
}
$record.status = 'completed'; $record.finished_utc = [DateTime]::UtcNow.ToString('o')
StoreJson $record "$out/contract.json"
Write-Output "Completed fixed-data initialization comparison: $out"
