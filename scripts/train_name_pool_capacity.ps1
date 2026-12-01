param(
    [int]$Epochs = 10,
    [string]$Arms = 'pool008,pool3200,real',
    [switch]$SkipExisting
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)

function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function SaveJson($Value, [string]$Path) { $Value | ConvertTo-Json -Depth 40 | Set-Content -LiteralPath $Path -Encoding utf8 }

$pkg = 'data/reasoning-diagnostics/name-pool-capacity-v1'
$holdoutPkg = 'data/reasoning-diagnostics/name-pool-scaling-v2'
$out = 'out/reasoning-expansion/name-pool-capacity-v1'
$sourceTrain = 'data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl'
$persona = 'data/reasoning-single-fact-semantic/v2/persona.json'
$template = 'out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json'
$anchor = 'data/reasoning-diagnostics/answer-only-values-v2/exact-anchor-and-same-pair-two-by-two.direct.jsonl'
$sizeUnknown = 'data/reasoning-diagnostics/answer-only-values-v2/old-size-unknown-regression.direct.jsonl'
$infoRegression = 'data/reasoning-diagnostics/answer-only-values-v2/information-regression.direct.jsonl'
$go = 'C:\Users\zx187\.cache\codex-runtimes\go1.27.0\bin\go.exe'
$rows = 20000
$steps = [int]($Epochs * $rows / 8)
$armList = @($Arms.Split(',') | ForEach-Object { $_.Trim() })

foreach ($path in @("$pkg/manifest.json", "$holdoutPkg/new-name-holdout.direct.jsonl", "$pkg/real-name-holdout.direct.jsonl", $sourceTrain, $persona, $template, $anchor, $sizeUnknown, $infoRegression)) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing pinned input: $path" }
}
foreach ($arm in $armList) {
    foreach ($path in @("$pkg/train.$arm.jsonl", "$pkg/fit-probe.$arm.jsonl")) {
        if (-not (Test-Path -LiteralPath $path)) { throw "Missing arm file: $path" }
    }
}
$manifest = Get-Content -LiteralPath "$pkg/manifest.json" -Raw -Encoding utf8 | ConvertFrom-Json
if ($manifest.status -ne 'frozen-before-training') { throw 'The capacity package is not frozen.' }
foreach ($name in $manifest.file_hashes.PSObject.Properties.Name) {
    if ((Digest "$pkg/$name") -ne $manifest.file_hashes.$name) { throw "Frozen file hash changed: $name" }
}
$neutralTemplateHash = (Digest $template)
foreach ($arm in $armList) {
    $poolSize = $manifest.arms.$arm.pool_size
    if (-not $poolSize) { throw "Arm not in manifest: $arm" }
}
if ($manifest.holdouts.synthetic_sha256 -ne (Digest "$holdoutPkg/new-name-holdout.direct.jsonl")) { throw 'Synthetic holdout hash changed.' }
if ($manifest.holdouts.real_sha256 -ne (Digest "$pkg/real-name-holdout.direct.jsonl")) { throw 'Real holdout hash changed.' }

[void][IO.Directory]::CreateDirectory($out)
$binary = "$out/tinygpt.exe"
if (-not (Test-Path -LiteralPath $binary)) {
    & $go build -o $binary .
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $binary)) { throw 'Failed to build TinyGPT binary.' }
}
$neutral = "$out/nameneutral-init.json"
if (-not (Test-Path -LiteralPath $neutral)) {
    & $binary model-init -template $template -out $neutral -seed 42
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $neutral)) { throw 'Failed to create name-neutral init.' }
}

$contractPath = "$out/contract.json"
$contract = [ordered]@{
    schema = 'name-pool-capacity-v1'
    status = 'running'
    hypothesis = 'Past the memorisation budget, a large entity-name pool must be solved by structural binding rather than recall.'
    intervention = 'One template and one balanced label distribution; 20,000 rows per arm; only the entity name pool differs.'
    package_manifest = "$pkg/manifest.json"; package_manifest_sha256 = Digest "$pkg/manifest.json"
    source_data = $sourceTrain; source_data_sha256 = Digest $sourceTrain
    template_checkpoint = $template; template_sha256 = $neutralTemplateHash
    neutral_init = $neutral; neutral_init_sha256 = Digest $neutral
    persona = $persona; persona_sha256 = Digest $persona
    binary = $binary; binary_sha256 = Digest $binary
    model = '3 layers / 64 dimensions / 4 heads / embedded vocabulary / context 4096'
    optimizer = 'fresh Adam'; seed = 42; learning_rate = 0.0003; batch = 8; workers = 8
    rows_per_arm = $rows; epochs = $Epochs; updates = $steps
    kernel = 'fast-kernel (flat buffers, math-equivalent to the Value path)'
    loss = 'full direct target, final-answer-weight 1, decision_loss_share=0.5'
    decode = 'direct greedy, max 16 tokens, strict parser, normal stop reported'
    arms = $armList
    evaluation_sets = @()
    results = @()
    deployment = $false
}
SaveJson $contract $contractPath

$sets = @(
    [pscustomobject]@{ name = 'synthetic-holdout'; file = "$holdoutPkg/new-name-holdout.direct.jsonl" },
    [pscustomobject]@{ name = 'real-name-holdout'; file = "$pkg/real-name-holdout.direct.jsonl" },
    [pscustomobject]@{ name = 'public-anchor-four-directions'; file = $anchor },
    [pscustomobject]@{ name = 'public-size-unknown'; file = $sizeUnknown },
    [pscustomobject]@{ name = 'public-information-regression'; file = $infoRegression }
)

function Measure-Set([string]$arm, [string]$model, [string]$name, [string]$cases, [string]$training) {
    $report = "$out/$arm-$name.raw.json"
    & $binary eval-reasoning -model $model -cases $cases -training $training -persona $persona -answer-format direct -tokens 16 -out $report *> "$report.log"
    if ($LASTEXITCODE -ne 0) { throw "Evaluation failed: $arm / $name" }
    $raw = Get-Content -LiteralPath $report -Raw -Encoding utf8 | ConvertFrom-Json
    $script:contract.evaluation_sets += [pscustomobject]@{
        arm = $arm; name = $name; rows = $raw.results.Count
        correct = @($raw.results | Where-Object correct).Count
        format = @($raw.results | Where-Object { $_.unknown_chars -eq 0 }).Count
        parsed = @($raw.results | Where-Object { $_.predicted -ne '' }).Count
        normal_stop = @($raw.results | Where-Object { $_.stop_reason -eq 'stop' }).Count
        cases_sha256 = Digest $cases; report = $report; report_sha256 = Digest $report
        scene_consistency = $raw.scene_consistency
    }
}

foreach ($arm in $armList) {
    $trainFile = "$pkg/train.$arm.jsonl"
    $checkpoint = "$out/$arm-epoch$Epochs.json"
    if ($SkipExisting -and (Test-Path -LiteralPath $checkpoint)) {
        Write-Output "[skip] $arm exists"
    } else {
        if (Test-Path -LiteralPath $checkpoint) { throw "Preserving existing checkpoint: $checkpoint" }
        & $binary train-chat -data $trainFile -persona $persona -init $neutral -tokenizer-from-init `
            -dim 64 -layers 3 -batch 8 -workers 8 -lr 0.0003 -seed 42 -steps $steps `
            -log-every 1000 -save-every 0 -loss-samples 256 -final-answer-weight 1 -decision-loss-share 0.5 `
            -fast-kernel -out $checkpoint 2>&1 | Tee-Object -FilePath "$out/train-$arm.log"
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $checkpoint)) {
            throw "Training failed for $arm; partial artifacts preserved."
        }
    }
    $contract.results += [pscustomobject]@{ arm = $arm; checkpoint = $checkpoint; checkpoint_sha256 = Digest $checkpoint }
    SaveJson $contract $contractPath

    Measure-Set $arm $checkpoint "fit-$arm" "$pkg/fit-probe.$arm.jsonl" $trainFile
    foreach ($set in $sets) { Measure-Set $arm $checkpoint $set.name $set.file $sourceTrain }
    $contract.status = "evaluated:${arm}"
    SaveJson $contract $contractPath
}

$contract.status = 'complete'
SaveJson $contract $contractPath
Write-Output "Completed capacity run: $out"
