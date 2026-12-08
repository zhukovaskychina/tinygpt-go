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
$persona = 'data/persona/rabbit.json'
$manifest = "$data/manifest.json"
$mergeManifest = "$data/combined-train-manifest.json"
$random64 = 'out/reasoning-expansion/v4-initialization-contrast-v1/random-step500.json'
$out = 'out/reasoning-expansion/v4-width-contrast-v1'
$expected = @{
    $binary = 'c7a13719102ad0cfffd3ee281bbe47bb78b23b5c69d0543cc16050d6fd578cd5'
    $train = '8516d229fa7f39aeccaa15ace94e317c314818c4db8d4cece9f89d5cbcc44efd'
    $vocab = '8588536caeaae5260cab404d7afa1247d5ac08de01f908590646d767bb139e58'
    $manifest = 'c143b58b3d7bdc6dc93e710aa5c1d2a0633d0256f0ccd4145cd2f2541d8573d8'
    $mergeManifest = '4e041447c9870f7ba87a6cd126ccf1c6bd8ba760ec957300f593075a728e90b6'
    $persona = '14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51'
}
$prior = Get-Content -LiteralPath 'out/reasoning-expansion/v4-initialization-contrast-v1/contract.json' -Raw -Encoding utf8 | ConvertFrom-Json
$random64Hash = Digest $random64
if ($random64Hash -ne $prior.arms.Where({$_.task -eq 'size' -and $_.arm -eq 'random'}).model_sha256) { throw 'Random 64-dim baseline differs from its recorded hash.' }
$expected[$random64] = $random64Hash
foreach ($path in $expected.Keys) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing pinned input: $path" }
    if ((Digest $path) -ne $expected[$path]) { throw "Pinned input changed: $path" }
}
if (Test-Path -LiteralPath $out) { throw "Preserving existing experiment: $out" }
$combined = Get-Content -LiteralPath $mergeManifest -Raw -Encoding utf8 | ConvertFrom-Json
if ($combined.output.rows -ne 4032 -or $combined.output.sha256 -ne (Digest $train)) { throw 'Frozen training manifest mismatch.' }
$inventory = Get-Content -LiteralPath $vocab -Raw -Encoding utf8
$baseline = Get-Content -LiteralPath $random64 -Raw -Encoding utf8 | ConvertFrom-Json
if ($inventory.Length -ne 647 -or $baseline.vocabulary -ne $inventory -or $baseline.config.vocab_size -ne 649 -or
    $baseline.config.context -ne 4096 -or $baseline.config.dim -ne 64 -or $baseline.config.layers -ne 3 -or $baseline.config.heads -ne 4) {
    throw 'Random 64-dim control does not match the pinned model/vocabulary contract.'
}
$devExpected = @{ 'size'='cf033e27d574c9d004577d2af78103b549e667d4ef5f69c4f75b0eb18480a442'; 'information'='62d86f29c5443406368088527554516da01f528b796af69403fa2a468f0e02d4' }
foreach ($task in @('size','information')) {
    if ((Digest "$data/$task-dev.proof.jsonl") -ne $devExpected[$task]) { throw "Frozen development file changed: $task" }
}

[void][IO.Directory]::CreateDirectory($out)
$record = [ordered]@{
    status = 'running'
    question = 'Does doubling hidden width alone improve v4 reasoning under the same data, random initialization procedure, seed, optimizer, sampler, and training budget?'
    intervention = 'hidden dimension 64 -> 128; all other settings held fixed against the random-init 64-dim arm'
    started_utc = [DateTime]::UtcNow.ToString('o')
    training_file = $train; training_sha256 = Digest $train; training_rows = 4032
    vocabulary_file = $vocab; vocabulary_sha256 = Digest $vocab; character_inventory_size = 647; vocab_size = 649
    persona = $persona; persona_sha256 = Digest $persona
    binary = $binary; binary_sha256 = Digest $binary
    architecture_control = '3 layers / 64 dim / 4 heads / vocab 649 / context 4096'
    architecture_treatment = '3 layers / 128 dim / 4 heads / vocab 649 / context 4096'
    random64_checkpoint = $random64; random64_sha256 = $random64Hash
    seed = 42; updates = 500; batch = 8; workers = 4; learning_rate = 0.0008; fresh_adam = $true
    target = 'generic proof'; decision_loss_share = 0; final_answer_weight = 1
    dev_policy = 'previously opened v4 development only; same strict proof parser; diagnostic, not selection or blind evaluation'
    sealed_test_opened = $false; deployment = $false; evaluations = @()
}
SaveJson $record "$out/contract.json"
$env:GOMAXPROCS = '8'; $env:GOGC = '200'
$random128 = "$out/random128-step500.json"
$argsTrain = [string[]]@('train-chat','-data',$train,'-vocab',$vocab,'-persona',$persona,'-dim','128','-layers','3','-batch','8','-workers','4','-lr','0.0008','-seed','42','-steps','500','-log-every','100','-save-every','500','-loss-samples','96','-final-answer-weight','1','-decision-loss-share','0','-save-state','-out',$random128)
& $binary @argsTrain 2>&1 | Tee-Object -FilePath "$out/random128-train.log"
if ($LASTEXITCODE -ne 0) { throw 'Random 128-dim training failed.' }
$state = Get-Content -LiteralPath "$random128.adam.json" -Raw -Encoding utf8 | ConvertFrom-Json
if ($state.payload.step -ne 500 -or $state.payload.lr -ne 0.0008 -or $state.payload.batch -ne 8 -or $state.payload.seed -ne 42 -or $state.payload.dataset_sha256 -ne (Digest $train)) {
    throw 'Random 128-dim optimizer state failed verification.'
}

foreach ($task in @('size','information')) {
    $dev = "$data/$task-dev.proof.jsonl"
    foreach ($arm in @(@('random64', $random64), @('random128', $random128))) {
        $label = $arm[0]; $model = $arm[1]; $report = "$out/$task-$label-dev.json"
        & $binary eval-reasoning -model $model -cases $dev -training $train -persona $persona -answer-format proof -tokens 64 -out $report 2>&1 | Tee-Object -FilePath ($report + '.log')
        if ($LASTEXITCODE -ne 0) { throw "Evaluation failed: $task/$label" }
        $raw = Get-Content -LiteralPath $report -Raw -Encoding utf8 | ConvertFrom-Json
        if ($raw.results.Count -ne 384 -or $raw.answer_format -ne 'proof' -or $raw.random_baseline) { throw "Incomplete evaluation: $task/$label" }
        $correct = 0; $format = 0; $stopped = 0
        foreach ($result in $raw.results) { if ($result.correct) { $correct++ }; if (-not $result.error) { $format++ }; if ($result.stop_reason -eq 'stop') { $stopped++ } }
        $record.evaluations += [pscustomobject]@{task=$task;arm=$label;model=$model;model_sha256=(Digest $model);dev=$dev;dev_sha256=(Digest $dev);correct=$correct;rows=384;format=$format;normal_stop=$stopped;scene_consistency=$raw.scene_consistency;report=$report;report_sha256=(Digest $report)}
        StoreJson $record "$out/contract.json"
    }
}
$record.status = 'completed'; $record.finished_utc = [DateTime]::UtcNow.ToString('o')
StoreJson $record "$out/contract.json"
Write-Output "Completed one-factor width contrast: $out"
