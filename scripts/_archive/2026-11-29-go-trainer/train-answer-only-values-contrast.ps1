param()
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)))
function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function SaveJson($Value, [string]$Path) { $Value | ConvertTo-Json -Depth 30 | Set-Content -LiteralPath $Path -Encoding utf8 }

$pkg = 'data/reasoning-diagnostics/answer-only-values-v2'
$out = 'out/reasoning-expansion/answer-only-values-ab-v2'
$bin = "$out/tinygpt.exe"
$sourceBin = 'out/tinygpt-v3-loss.exe'
$train = 'data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl'
$persona = 'data/reasoning-single-fact-semantic/v2/persona.json'
$init = 'out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json'
$selected = 'out/reasoning-expansion/semantic-contrast-v1/size/size-direct-s42/step000500.json'
$controlSource = 'out/tinygpt-v3-loss.exe'
foreach ($p in @("$pkg/manifest.json",$train,$persona,$init,$selected,$controlSource)) { if (-not (Test-Path -LiteralPath $p)) { throw "Missing pinned input: $p" } }
if (Test-Path -LiteralPath $out) { throw "Preserving prior answer-only experiment: $out" }
if ((Digest $sourceBin) -ne 'c7a13719102ad0cfffd3ee281bbe47bb78b23b5c69d0543cc16050d6fd578cd5' -or
    (Digest $train) -ne 'a1ff95e6889d8467be6ad99144edde7bd3cd42959338672d33c833d75b221bf6' -or
    (Digest $persona) -ne '8dae5731fdfb71e57ea32a5ef701246f368c3659c3a8d72059a247d678f20888' -or
    (Digest $init) -ne 'c65474ca6d0e8622b267286e6d560a2dcd83bdd49b18738140214e3b74e87198' -or
    (Digest $selected) -ne '15ac0f199bd142dea5bc8133307482446f6837a72a532ddf2f7f7bb6d560f4eb') { throw 'A frozen checkpoint/data/persona/baseline binary hash changed.' }
$manifest = Get-Content -LiteralPath "$pkg/manifest.json" -Raw -Encoding utf8 | ConvertFrom-Json
if ($manifest.status -ne 'frozen-before-training' -or $manifest.new_pair_rows -ne 32 -or -not $manifest.all_pair_directions_grouped) { throw 'Diagnostic set was not correctly frozen.' }
[void][IO.Directory]::CreateDirectory($out)
$go = 'C:\Users\zx187\.cache\codex-runtimes\go1.27.0\bin\go.exe'
& $go build -o $bin .
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $bin)) { throw 'Failed to build the current pure-Go training/evaluation binary.' }
$binaryHash = Digest $bin
$preflight = "$out/current-binary-anchor-reproduction.raw.json"
& $bin eval-reasoning -model $selected -cases "$pkg/exact-original-anchor.direct.jsonl" -training $train -persona $persona -tokens 16 -answer-format direct -out $preflight *> "$preflight.log"
if ($LASTEXITCODE -ne 0) { throw 'New binary baseline reproduction failed before training.' }
$preflightResult = Get-Content -LiteralPath $preflight -Raw -Encoding utf8 | ConvertFrom-Json
if ($preflightResult.results.Count -ne 1 -or $preflightResult.results[0].generated -ne '答案：无法确定。' -or $preflightResult.results[0].stop_reason -ne 'stop') { throw 'New binary did not reproduce the exact frozen baseline failure; refusing A/B.' }

$contract = [ordered]@{
    schema='answer-only-values-single-variable-ab-v1'; status='running'
    root_failure='sf-size-64abad42fb0846e5d2a218e6: exact direct-generation answer was 无法确定, gold 是'
    intervention='only loss mask: baseline supervises its original full target with decision_loss_share=0.5; treatment keeps exactly the full answer-value span active and uses the original full-target weighted mass as denominator.'
    baseline_loss='The direct class-initial token receives 50% of each example loss. The remaining 50% is shared across all other supervised assistant target tokens, including 答案：, punctuation, newline and EOS. For 无法确定, 无 has the decision weight; 确/定 retain their original per-token weights.'
    treatment_mask='All tokens in the full direct value 是 / 否 / 无法确定 are active. 答案：, terminal 。, dialog newline and EOS have zero direct loss. Input IDs, target IDs, order, prompt, tokenizer and forward context are unchanged.'
    normalization='Keep the baseline sum of all full-target weights as denominator; retained answer-token gradients at every answer position therefore match baseline exactly, while direct non-answer losses are zero. Loss scalar magnitude is not comparable.'
    init_checkpoint=$init; init_sha256=Digest $init; selected_reference=$selected; selected_sha256=Digest $selected
    training_data=$train; training_sha256=Digest $train; training_rows=1600
    persona=$persona; persona_sha256=Digest $persona
    source_binary=$sourceBin; source_binary_sha256=Digest $sourceBin; experiment_binary=$bin; experiment_binary_sha256=$binaryHash
    architecture='3 layers / 64 dimensions / 4 heads / vocab embedded in same init / context 4096'
    optimizer='fresh Adam in both arms'; lr=0.0003; seed=42; batch=8; workers=4; updates=500
    loss_monitor_samples=96; monitor_only=$true; sampling='existing category-balanced sampler; identical seed/order rule'
    protocol='direct'; evaluation='free generation, deterministic greedy, 16-token cap, strict parse; report normal stop/format'
    diagnostic_manifest_sha256=Digest "$pkg/manifest.json"; data_file_hashes=$manifest.files
    adam_state_saved=$false; resume_supported=$false; deployment=$false
    control_checkpoint=''; treatment_checkpoint=''; selected_hash_match_after_control=$null; evaluations=@()
}
SaveJson $contract "$out/contract.json"

foreach ($arm in @('control','answer-only-values')) {
    $model = "$out/$arm-step500.json"
    $argsTrain = [System.Collections.Generic.List[string]]::new()
    foreach ($arg in @('train-chat','-data',$train,'-persona',$persona,'-init',$init,'-tokenizer-from-init','-dim','64','-layers','3','-batch','8','-workers','4','-lr','0.0003','-seed','42','-steps','500','-log-every','100','-save-every','0','-loss-samples','96','-final-answer-weight','1','-decision-loss-share','0.5','-out',$model)) { $argsTrain.Add($arg) }
    if ($arm -eq 'answer-only-values') { $argsTrain.Add('-answer-only-values-loss') }
    $trainArgs = $argsTrain.ToArray()
    & $bin @trainArgs 2>&1 | Tee-Object -FilePath "$out/$arm-train.log"
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $model)) { throw "Training failed for $arm; preserve artifacts in $out" }
    if ($arm -eq 'control') {
        $contract.control_checkpoint=$model; $contract.control_sha256=Digest $model
        $contract.selected_hash_match_after_control=(Digest $model) -eq (Digest $selected)
        SaveJson $contract "$out/contract.json"
    } else {
        $contract.treatment_checkpoint=$model; $contract.treatment_sha256=Digest $model
        SaveJson $contract "$out/contract.json"
    }
}

$jobs = @(
    [pscustomobject]@{name='selected-reference';model=$selected},
    [pscustomobject]@{name='control';model="$out/control-step500.json"},
    [pscustomobject]@{name='answer-only-values';model="$out/answer-only-values-step500.json"}
)
$caseSets = @(
    [pscustomobject]@{name='original-anchor';file="$pkg/exact-original-anchor.direct.jsonl"},
    [pscustomobject]@{name='anchor-two-by-two';file="$pkg/exact-anchor-and-same-pair-two-by-two.direct.jsonl"},
    [pscustomobject]@{name='new-name-directions';file="$pkg/new-name-direction-families.direct.jsonl"},
    [pscustomobject]@{name='old-size-unknown-regression';file="$pkg/old-size-unknown-regression.direct.jsonl"},
    [pscustomobject]@{name='information-regression';file="$pkg/information-regression.direct.jsonl"}
)
foreach ($job in $jobs) {
    foreach ($set in $caseSets) {
        $report = "$out/$($job.name)-$($set.name).raw.json"
        & $bin eval-reasoning -model $job.model -cases $set.file -training $train -persona $persona -answer-format direct -tokens 16 -out $report *> "$report.log"
        if ($LASTEXITCODE -ne 0) { throw "Evaluation failed: $($job.name)/$($set.name)" }
        $raw = Get-Content -LiteralPath $report -Raw -Encoding utf8 | ConvertFrom-Json
        if ($raw.answer_format -ne 'direct' -or $raw.results.Count -eq 0) { throw "Invalid evaluation output: $($job.name)/$($set.name)" }
        $correct=@($raw.results|Where-Object correct).Count; $format=@($raw.results|Where-Object { -not $_.error }).Count; $stopped=@($raw.results|Where-Object { $_.stop_reason -eq 'stop' }).Count
        $record=[pscustomobject]@{arm=$job.name;case_set=$set.name;rows=$raw.results.Count;correct=$correct;format=$format;normal_stop=$stopped;groups=$raw.scene_consistency;model_sha256=Digest $job.model;cases_sha256=Digest $set.file;report=$report;report_sha256=Digest $report}
        $contract.evaluations += $record; SaveJson $contract "$out/contract.json"
    }
}
$contract.status='training-and-frozen-evaluations-complete'
SaveJson $contract "$out/contract.json"
Write-Output "Completed fixed answer-only A/B and frozen evaluations: $out"
