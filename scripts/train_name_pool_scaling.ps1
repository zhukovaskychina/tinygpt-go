param(
    [string]$Checkpoints = '500,1000,2000',
    [switch]$SkipExisting
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)

function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function SaveJson($Value, [string]$Path) { $Value | ConvertTo-Json -Depth 40 | Set-Content -LiteralPath $Path -Encoding utf8 }

$pkg = 'data/reasoning-diagnostics/name-pool-scaling-v2'
$out = 'out/reasoning-expansion/name-pool-scaling-v2'
$sourceTrain = 'data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl'
$persona = 'data/reasoning-single-fact-semantic/v2/persona.json'
$template = 'out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json'
$anchor = 'data/reasoning-diagnostics/answer-only-values-v2/exact-anchor-and-same-pair-two-by-two.direct.jsonl'
$sizeUnknown = 'data/reasoning-diagnostics/answer-only-values-v2/old-size-unknown-regression.direct.jsonl'
$infoRegression = 'data/reasoning-diagnostics/answer-only-values-v2/information-regression.direct.jsonl'
$go = 'C:\Users\zx187\.cache\codex-runtimes\go1.27.0\bin\go.exe'
$stepList = @($Checkpoints.Split(',') | ForEach-Object { [int]$_.Trim() })

$arms = @('pool008', 'pool0160', 'pool3200', 'real173')
foreach ($path in @("$pkg/manifest.json", $sourceTrain, $persona, $template, $anchor, $sizeUnknown, $infoRegression)) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing pinned input: $path" }
}
foreach ($arm in $arms) {
    foreach ($path in @("$pkg/train.$arm.jsonl", "$pkg/fit-probe.$arm.jsonl")) {
        if (-not (Test-Path -LiteralPath $path)) { throw "Missing arm file: $path" }
    }
}
if (-not (Test-Path -LiteralPath "$pkg/new-name-holdout.direct.jsonl") -or -not (Test-Path -LiteralPath "$pkg/real-name-holdout.direct.jsonl")) {
    throw 'Missing frozen holdout files.'
}

$manifest = Get-Content -LiteralPath "$pkg/manifest.json" -Raw -Encoding utf8 | ConvertFrom-Json
if ($manifest.status -ne 'frozen-before-training') { throw 'The package is not frozen.' }
if ((Digest $sourceTrain) -ne $manifest.training_source_sha256 -or (Digest $template) -ne $manifest.init_sha256) {
    throw 'Source training data or template checkpoint hash changed.'
}
foreach ($name in $manifest.file_hashes.PSObject.Properties.Name) {
    if ((Digest "$pkg/$name") -ne $manifest.file_hashes.$name) { throw "Frozen file hash changed: $name" }
}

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
    schema = 'name-pool-scaling-v2'
    status = 'running'
    hypothesis = 'Entity-name pools larger than any memorisable combination force structural fact/query binding instead of name lookup.'
    intervention = 'Same rows, labels, categories, order, template and update budget; only entity surface strings differ. All arms start from the same name-neutral random init so no arm inherits the eight source names.'
    package_manifest = "$pkg/manifest.json"; package_manifest_sha256 = Digest "$pkg/manifest.json"
    source_data = $sourceTrain; source_data_sha256 = Digest $sourceTrain
    template_checkpoint = $template; template_sha256 = Digest $template
    neutral_init = $neutral; neutral_init_sha256 = Digest $neutral
    persona = $persona; persona_sha256 = Digest $persona
    binary = $binary; binary_sha256 = Digest $binary
    model = '3 layers / 64 dimensions / 4 heads / embedded vocabulary / context 4096'
    optimizer = 'fresh Adam'; seed = 42; learning_rate = 0.0003; batch = 8; workers = 8
    checkpoints = $stepList
    kernel = 'fast-kernel (flat buffers, math-equivalent to the Value path)'
    loss = 'full direct target, final-answer-weight 1, decision_loss_share=0.5'
    decode = 'direct greedy, max 16 tokens, strict parser, normal stop reported'
    arms = $arms
    evaluation_sets = @()
    results = @()
    deployment = $false
}
SaveJson $contract $contractPath

$sets = @(
    [pscustomobject]@{ name = 'synthetic-holdout'; file = "$pkg/new-name-holdout.direct.jsonl" },
    [pscustomobject]@{ name = 'real-name-holdout'; file = "$pkg/real-name-holdout.direct.jsonl" },
    [pscustomobject]@{ name = 'public-anchor-four-directions'; file = $anchor },
    [pscustomobject]@{ name = 'public-size-unknown'; file = $sizeUnknown },
    [pscustomobject]@{ name = 'public-information-regression'; file = $infoRegression }
)

function Measure-Set([string]$arm, [string]$model, [string]$name, [string]$cases, [string]$training, [int]$steps) {
    $report = "$out/$arm-step$steps-$name.raw.json"
    & $binary eval-reasoning -model $model -cases $cases -training $training -persona $persona -answer-format direct -tokens 16 -out $report *> "$report.log"
    if ($LASTEXITCODE -ne 0) { throw "Evaluation failed: $arm / $steps / $name" }
    $raw = Get-Content -LiteralPath $report -Raw -Encoding utf8 | ConvertFrom-Json
    $correct = @($raw.results | Where-Object correct).Count
    $format = @($raw.results | Where-Object { $_.unknown_chars -eq 0 }).Count
    $parsed = @($raw.results | Where-Object { $_.predicted -ne '' }).Count
    $stopped = @($raw.results | Where-Object { $_.stop_reason -eq 'stop' }).Count
    $script:contract.evaluation_sets += [pscustomobject]@{
        arm = $arm; steps = $steps; name = $name; rows = $raw.results.Count; correct = $correct
        format = $format; parsed = $parsed; normal_stop = $stopped; cases_sha256 = Digest $cases
        report = $report; report_sha256 = Digest $report; scene_consistency = $raw.scene_consistency
    }
}

foreach ($arm in $arms) {
    $trainFile = "$pkg/train.$arm.jsonl"
    foreach ($steps in $stepList) {
        $checkpoint = "$out/$arm-step$steps.json"
        if ($SkipExisting -and (Test-Path -LiteralPath $checkpoint)) {
            Write-Output "[skip] $arm / $steps exists"
        } else {
            if (Test-Path -LiteralPath $checkpoint) { throw "Preserving existing checkpoint: $checkpoint" }
            & $binary train-chat -data $trainFile -persona $persona -init $neutral -tokenizer-from-init `
                -dim 64 -layers 3 -batch 8 -workers 8 -lr 0.0003 -seed 42 -steps $steps `
                -log-every 250 -save-every 0 -loss-samples 96 -final-answer-weight 1 -decision-loss-share 0.5 `
                -fast-kernel -out $checkpoint 2>&1 | Tee-Object -FilePath "$out/train-$arm-step$steps.log"
            if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $checkpoint)) {
                throw "Training failed for $arm / $steps; partial artifacts preserved."
            }
        }
        $contract.results += [pscustomobject]@{ arm = $arm; steps = $steps; checkpoint = $checkpoint; checkpoint_sha256 = Digest $checkpoint }
        SaveJson $contract $contractPath

        Measure-Set $arm $checkpoint "fit-$arm" "$pkg/fit-probe.$arm.jsonl" $trainFile $steps
        foreach ($set in $sets) { Measure-Set $arm $checkpoint $set.name $set.file $sourceTrain $steps }
        $contract.status = "evaluated:${arm}:${steps}"
        SaveJson $contract $contractPath
    }
}

$contract.status = 'complete'
SaveJson $contract $contractPath
Write-Output "Completed name-pool scaling run: $out"
