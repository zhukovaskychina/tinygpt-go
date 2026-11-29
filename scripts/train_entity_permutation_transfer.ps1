param()
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)

function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function SaveJson($Value, [string]$Path) { $Value | ConvertTo-Json -Depth 40 | Set-Content -LiteralPath $Path -Encoding utf8 }

$pkg = 'data/reasoning-diagnostics/entity-permutation-transfer-v1'
$out = 'out/reasoning-expansion/entity-permutation-transfer-v1'
$train = "$pkg/train.entity-permuted.jsonl"
$holdout = "$pkg/new-name-pair-and-unknown-holdout.direct.jsonl"
$sourceTrain = 'data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl'
$persona = 'data/reasoning-single-fact-semantic/v2/persona.json'
$init = 'out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json'
$control = 'out/reasoning-expansion/answer-only-values-ab-v2/control-step500.json'
$anchor = 'data/reasoning-diagnostics/answer-only-values-v2/exact-anchor-and-same-pair-two-by-two.direct.jsonl'
$sizeUnknown = 'data/reasoning-diagnostics/answer-only-values-v2/old-size-unknown-regression.direct.jsonl'
$infoRegression = 'data/reasoning-diagnostics/answer-only-values-v2/information-regression.direct.jsonl'
$go = 'C:\Users\zx187\.cache\codex-runtimes\go1.27.0\bin\go.exe'

foreach ($path in @("$pkg/manifest.json", $train, $holdout, $sourceTrain, $persona, $init, $control, $anchor, $sizeUnknown, $infoRegression)) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing pinned input: $path" }
}
if (Test-Path -LiteralPath $out) { throw "Preserving prior experiment output: $out" }
$manifest = Get-Content -LiteralPath "$pkg/manifest.json" -Raw -Encoding utf8 | ConvertFrom-Json
if ($manifest.status -ne 'frozen-before-training' -or $manifest.heldout_rows -ne 48 -or $manifest.heldout_pairs -ne 8) { throw 'The new-name holdout is not frozen as expected.' }
if ((Digest $sourceTrain) -ne $manifest.training_source_sha256 -or (Digest $init) -ne $manifest.init_sha256) { throw 'Source training data or init checkpoint hash changed.' }
if ((Digest $control) -ne '15ac0f199bd142dea5bc8133307482446f6837a72a532ddf2f7f7bb6d560f4eb') { throw 'Pinned replay control is not the original selected checkpoint.' }

[void][IO.Directory]::CreateDirectory($out)
$binary = "$out/tinygpt.exe"
& $go build -o $binary .
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $binary)) { throw 'Failed to build current TinyGPT binary.' }
$binaryHash = Digest $binary
$contract = [ordered]@{
    schema = 'entity-permutation-transfer-single-intervention-v1'
    status = 'preflight'
    hypothesis = 'Per-example bijective entity renaming will reduce name-identity shortcuts and improve transfer to unseen relation pairs.'
    intervention = 'Only the eight source entity strings in each input row are consistently permuted to a fixed, disjoint alias pool. Same 1600 rows, labels, categories, sampler, optimizer, loss, checkpoint, decoding, and update budget.'
    source_data = $sourceTrain; source_data_sha256 = Digest $sourceTrain
    treatment_data = $train; treatment_data_sha256 = Digest $train; treatment_rows = 1600
    manifest = "$pkg/manifest.json"; manifest_sha256 = Digest "$pkg/manifest.json"
    treatment_alias_pool = $manifest.training_alias_pool; heldout_names = $manifest.heldout_names
    init = $init; init_sha256 = Digest $init
    control_checkpoint = $control; control_sha256 = Digest $control
    persona = $persona; persona_sha256 = Digest $persona
    binary = $binary; binary_sha256 = $binaryHash
    model = '3 layers / 64 dimensions / 4 heads / fixed embedded vocabulary / context 4096'
    optimizer = 'fresh Adam'; seed = 42; learning_rate = 0.0003; batch = 8; workers = 4; updates = 500
    loss = 'same full direct target with decision_loss_share=0.5; no change to loss mask or normalization'
    sampler = 'existing uniform-category then uniform-row sampler; each category row count and category names preserved'
    decode = 'direct free generation; deterministic greedy; max 16 tokens; strict evaluator and normal-stop status'
    evaluation_sets = @(); deployment = $false
}
SaveJson $contract "$out/contract.json"

$sets = @(
    [pscustomobject]@{ name = 'unseen-name-pairs-and-unknown'; file = $holdout },
    [pscustomobject]@{ name = 'public-乙丁-four-directions'; file = $anchor },
    [pscustomobject]@{ name = 'public-size-unknown-regression'; file = $sizeUnknown },
    [pscustomobject]@{ name = 'public-information-regression'; file = $infoRegression }
)
foreach ($set in $sets) {
    $report = "$out/control-$($set.name).raw.json"
    & $binary eval-reasoning -model $control -cases $set.file -training $sourceTrain -persona $persona -answer-format direct -tokens 16 -out $report *> "$report.log"
    if ($LASTEXITCODE -ne 0) { throw "Control evaluation failed: $($set.name)" }
    $raw = Get-Content -LiteralPath $report -Raw -Encoding utf8 | ConvertFrom-Json
    $correct = @($raw.results | Where-Object correct).Count
    $format = @($raw.results | Where-Object { -not $_.error }).Count
    $stopped = @($raw.results | Where-Object { $_.stop_reason -eq 'stop' }).Count
    $contract.evaluation_sets += [pscustomobject]@{ arm='control'; name=$set.name; rows=$raw.results.Count; correct=$correct; format=$format; normal_stop=$stopped; cases_sha256=Digest $set.file; report=$report; report_sha256=Digest $report; scene_consistency=$raw.scene_consistency }
    SaveJson $contract "$out/contract.json"
}
$contract.status = 'control-evaluated-before-treatment'
SaveJson $contract "$out/contract.json"

$treatment = "$out/entity-permuted-step500.json"
& $binary train-chat -data $train -persona $persona -init $init -tokenizer-from-init -dim 64 -layers 3 -batch 8 -workers 4 -lr 0.0003 -seed 42 -steps 500 -log-every 100 -save-every 0 -loss-samples 96 -final-answer-weight 1 -decision-loss-share 0.5 -out $treatment 2>&1 | Tee-Object -FilePath "$out/train.log"
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $treatment)) { throw 'Entity-permutation treatment training failed; preserving all artifacts.' }
$contract.treatment_checkpoint = $treatment
$contract.treatment_sha256 = Digest $treatment
SaveJson $contract "$out/contract.json"

foreach ($set in $sets) {
    $report = "$out/treatment-$($set.name).raw.json"
    & $binary eval-reasoning -model $treatment -cases $set.file -training $sourceTrain -persona $persona -answer-format direct -tokens 16 -out $report *> "$report.log"
    if ($LASTEXITCODE -ne 0) { throw "Treatment evaluation failed: $($set.name)" }
    $raw = Get-Content -LiteralPath $report -Raw -Encoding utf8 | ConvertFrom-Json
    $correct = @($raw.results | Where-Object correct).Count
    $format = @($raw.results | Where-Object { -not $_.error }).Count
    $stopped = @($raw.results | Where-Object { $_.stop_reason -eq 'stop' }).Count
    $contract.evaluation_sets += [pscustomobject]@{ arm='entity-permutation'; name=$set.name; rows=$raw.results.Count; correct=$correct; format=$format; normal_stop=$stopped; cases_sha256=Digest $set.file; report=$report; report_sha256=Digest $report; scene_consistency=$raw.scene_consistency }
    SaveJson $contract "$out/contract.json"
}
$contract.status = 'complete-one-treatment-evaluated-once'
SaveJson $contract "$out/contract.json"
Write-Output "Completed fixed entity-permutation transfer contrast: $out"
