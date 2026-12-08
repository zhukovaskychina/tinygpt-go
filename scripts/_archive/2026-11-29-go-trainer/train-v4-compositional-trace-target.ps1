param()
$ErrorActionPreference='Stop'
$root=Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
Set-Location -LiteralPath $root
function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function SaveJson($Value,[string]$Path) {
    if(Test-Path -LiteralPath $Path) { throw "Preserve existing artifact: $Path" }
    $Value | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $Path -Encoding utf8
}
function Run([string]$Name,[string[]]$Arguments,[string]$Log) {
    & $binary @Arguments *> $Log
    if($LASTEXITCODE -ne 0) { throw "$Name failed; preserve and inspect $Log" }
}
function Evaluate([string]$Task,[string]$Cases) {
    Run "eval $Task dev" @(
        'eval-reasoning','-model',"$run/step001000.json",'-cases',$Cases,
        '-training',$training,'-persona',$persona,'-answer-format','proof','-tokens','96',
        '-out',"$run/$Task-dev.raw.json"
    ) "$run/$Task-dev.eval.log"
}
$run='out/reasoning-expansion/v4-compositional-trace-target-v1'
$dataDir='data/reasoning-expansion/v4-compositional-trace-target-v1'
$training="$dataDir/combined-train.compositional-trace.proof.jsonl"
$manifest="$dataDir/manifest.json"
$source='data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl'
$init='out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json'
$control='out/reasoning-expansion/v4-lr003-1000step-v1/step001000.json'
$persona='data/persona/rabbit.json'
$dataRoot='data/reasoning-expansion/v4-all-kinds-v2'
$sizeDev="$dataRoot/size-dev.proof.jsonl"
$infoDev="$dataRoot/information-dev.proof.jsonl"
$binary='out/reasoning-expansion/v4-answer-span-balance-v1/tinygpt.exe'
$expected=@{
    $source='8516d229fa7f39aeccaa15ace94e317c314818c4db8d4cece9f89d5cbcc44efd'
    $init='f298e0bd42b182072d40a2edef5633bf4d2c3bffead129cb2f594b5f800a5d6b'
    $control='2ef26d0b57a586848c307bf68ab848bf968be8a2743017aee2a9484fdd38e08a'
    $persona='14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51'
    $sizeDev='cf033e27d574c9d004577d2af78103b549e667d4ef5f69c4f75b0eb18480a442'
    $infoDev='62d86f29c5443406368088527554516da01f528b796af69403fa2a468f0e02d4'
    $binary='49aba71a7c334058383654143275610a395a8c9c2dab18a74f42ae8bc4c0da2b'
}
foreach($path in $expected.Keys) {
    if(-not (Test-Path -LiteralPath $path)) { throw "Missing pinned artifact: $path" }
    if((Digest $path) -ne $expected[$path]) { throw "Pinned artifact changed: $path" }
}
if(Test-Path -LiteralPath $run) { throw 'Preserve existing experiment output.' }
New-Item -ItemType Directory -Path $run | Out-Null
if(-not (Test-Path -LiteralPath $manifest)) {
    & python -B -X utf8 'scripts/prepare_v4_compositional_trace_target.py' *> "$run/data-prepare.log"
    if($LASTEXITCODE -ne 0) { throw 'Compositional trace target generation failed.' }
} else {
    'Reusing existing trace-target data; validating hashes.' | Set-Content "$run/data-prepare.log" -Encoding utf8
}
$dataContract=Get-Content $manifest -Raw | ConvertFrom-Json
if($dataContract.source.sha256 -ne $expected[$source] -or $dataContract.output.rows -ne 4032 -or -not $dataContract.invariants.only_assistant_target_changed -or (Digest $training) -ne $dataContract.output.sha256) { throw 'Trace target data contract failed.' }

$contract=[ordered]@{
    created_utc=[DateTime]::UtcNow.ToString('o')
    hypothesis='The prior target named no usable evidence or inference; a compact derivation using the support path and the exclusivity rule may teach facts to labels.'
    single_variable='assistant rationale content only; same prompts, answers, rows, order, splits, data sampler, initialization, vocabulary, architecture, and update settings'
    initial_checkpoint=$init
    initial_checkpoint_sha256=Digest $init
    proof_control_checkpoint=$control
    proof_control_checkpoint_sha256=Digest $control
    source_training_file=$source
    source_training_sha256=Digest $source
    treatment_training_file=$training
    treatment_training_sha256=Digest $training
    data_manifest_sha256=Digest $manifest
    architecture='3 layers / 64 dim / 4 heads / 649 vocabulary / context 4096'
    optimizer='fresh Adam, same as fixed proof control'
    seed=42
    updates=1000
    batch=8
    workers=4
    learning_rate=0.0003
    final_answer_weight=1
    decision_loss_share=0
    sampler='uniform task-category then uniform row'
    decode='greedy proof; max 96 tokens; no runtime solver'
    evaluation='same fixed size/information dev sets only; no test opened'
    binary_sha256=Digest $binary
    deployment=$false
}
SaveJson $contract "$run/contract.json"
$argsTrain=[string[]]@(
    'train-chat','-data',$training,'-persona',$persona,'-init',$init,'-tokenizer-from-init',
    '-dim','64','-layers','3','-batch','8','-workers','4','-lr','0.0003','-seed','42',
    '-steps','1000','-log-every','100','-save-every','500','-loss-samples','96',
    '-final-answer-weight','1','-decision-loss-share','0','-out',"$run/step001000.json"
)
Run 'fixed-data compositional trace target training' $argsTrain "$run/train.log"
Evaluate 'size' $sizeDev
Evaluate 'information' $infoDev
$summary=[ordered]@{
    schema='v4-compositional-trace-target-run-v1'
    contract_sha256=Digest "$run/contract.json"
    data_manifest_sha256=Digest $manifest
    checkpoint_sha256=Digest "$run/step001000.json"
    raw_sha256=@{
        'size-dev'=Digest "$run/size-dev.raw.json"
        'information-dev'=Digest "$run/information-dev.raw.json"
    }
    deployment=$false
}
SaveJson $summary "$run/summary.json"
& python -B -X utf8 'scripts/summarize_v4_compositional_trace_target.py'
if($LASTEXITCODE -ne 0) { throw 'Trace-target metrics aggregation failed.' }
Write-Output "Completed fixed-question compositional trace target contrast: $run"
