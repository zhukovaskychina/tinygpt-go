param()
$ErrorActionPreference='Stop'
$root=Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
Set-Location -LiteralPath $root
function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function SaveJson($Value,[string]$Path) {
    if(Test-Path -LiteralPath $Path) { throw "Preserve existing artifact: $Path" }
    $Value | ConvertTo-Json -Depth 24 | Set-Content -LiteralPath $Path -Encoding utf8
}
function CopyOrdered($Source) {
    $copy=[ordered]@{}
    foreach($key in $Source.Keys) { $copy[$key]=$Source[$key] }
    return $copy
}
function RunModel([string[]]$Arguments,[string]$Log) {
    $jobs=@(Get-CimInstance Win32_Process | Where-Object { $_.Name -in @('tinygpt-v3-counterfactual-ranking.exe','tinygpt-v3-loss.exe','tinygpt-v3-pair-sampler.exe','tinygpt.test.exe') })
    if($jobs.Count -ge 2) { throw 'Both research model slots are occupied.' }
    & $binary @Arguments > $Log 2>&1
    if($LASTEXITCODE -ne 0) { throw "Model call failed; preserve and inspect $Log" }
}
function Evaluate([string]$Checkpoint,[string]$Cases,[string]$Prefix) {
    RunModel @('eval-reasoning','-model',$Checkpoint,'-cases',$Cases,'-training',$train,'-persona',$persona,'-answer-format','proof','-tokens','64','-out',"$Prefix.raw.json") "$Prefix.eval.log"
}

$run='out/reasoning-expansion/original-33-counterfactual-ranking-v1'
if(Test-Path -LiteralPath $run) { throw 'Preserve existing output; choose a fresh run id.' }
$binary='out/tinygpt-v3-counterfactual-ranking.exe'
$init='out/reasoning-4k.json'
$train='data/reasoning-expansion/original-33-replay-v1/train.proof.jsonl'
$persona='data/persona/rabbit.json'
$dataRoot='data/reasoning-expansion/v4-all-kinds-v2'
$sizeDev="$dataRoot/size-dev.proof.jsonl"
$infoDev="$dataRoot/information-dev.proof.jsonl"
$sizeTest="$dataRoot/size-test.proof.jsonl"
$infoTest="$dataRoot/information-test.proof.jsonl"
$expected=@{
    $binary='b1c6039c6dc951db9b234ae5c5978c6c2db6b9afb72a6a1ad5d901f2bedaef49'
    $init='3f1f869504750bdf11b2601f4049ca21ae21dffbc2ac847b6367670715c157dc'
    $train='db8b48a08a1335b5939e389e96a763dd4f3f4ebe1abe159bfcb8fa6e28911f17'
    $persona='14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51'
}
foreach($path in $expected.Keys) {
    if(-not (Test-Path -LiteralPath $path)) { throw "Missing pinned artifact: $path" }
    if($expected[$path] -and (Digest $path) -ne $expected[$path]) { throw "Pinned artifact changed: $path" }
}

$control="$run/control"
$treatment="$run/treatment"
New-Item -ItemType Directory -Path $control,$treatment | Out-Null
$common=@('train-chat','-data',$train,'-persona',$persona,'-init',$init,'-tokenizer-from-init','-dim','64','-layers','3','-batch','8','-workers','4','-lr','0.0008','-seed','42','-steps','500','-log-every','100','-save-every','0','-loss-samples','96','-final-answer-weight','1','-decision-loss-share','0','-sample-counterfactual-pairs')
$contractBase=[ordered]@{
    created_utc=[DateTime]::UtcNow.ToString('o')
    initial_checkpoint=$init
    initial_checkpoint_sha256=(Digest $init)
    binary=$binary
    binary_sha256=(Digest $binary)
    architecture='3 layers / 64 dim / 4 heads / vocabulary 649 / context 4096'
    dataset=$train
    dataset_sha256=(Digest $train)
    data_rows=4000
    persona_sha256=(Digest $persona)
    updates=500
    batch=8
    workers=4
    seed=42
    learning_rate=0.0008
    optimizer='fresh Adam in each matched arm'
    sampler='counterfactual-pair-balanced-v1; same category and final query, different fact context and gold answer'
    target='unchanged original generic proof target'
    final_answer_weight=1
    decision_loss_share=0
    ranking_margin=1
    output_tokens=64
    test_policy='v2 public and v4 diagnostic sets have previously been opened; use as diagnostic only, no blind-test claim'
    runtime_solver=$false
    deployment=$false
}
$controlArgs=@($common + @('-out',"$control/step000500.json"))
$controlContract=CopyOrdered $contractBase
$controlContract['arm']='matched control; counterfactual ranking objective weight 0'
$controlContract['counterfactual_ranking_weight']=0
SaveJson $controlContract "$control/contract.json"
SaveJson @{created_utc=[DateTime]::UtcNow.ToString('o');arguments=$controlArgs;contract_sha256=(Digest "$control/contract.json")} "$control/training.contract.json"
$env:GOMAXPROCS='8'; $env:GOGC='200'
RunModel $controlArgs "$control/train.log"

$treatmentArgs=@($common + @('-counterfactual-ranking-weight','0.1','-out',"$treatment/step000500.json"))
$treatmentContract=CopyOrdered $contractBase
$treatmentContract['arm']='treatment; only change is the explicit paired fact-change ranking loss'
$treatmentContract['counterfactual_ranking_weight']=0.1
SaveJson $treatmentContract "$treatment/contract.json"
SaveJson @{created_utc=[DateTime]::UtcNow.ToString('o');arguments=$treatmentArgs;contract_sha256=(Digest "$treatment/contract.json")} "$treatment/training.contract.json"
RunModel $treatmentArgs "$treatment/train.log"

foreach($arm in @(@{dir=$control;cp="$control/step000500.json"},@{dir=$treatment;cp="$treatment/step000500.json"})) {
    Evaluate $arm.cp $sizeDev "$($arm.dir)/size-dev"
    Evaluate $arm.cp $infoDev "$($arm.dir)/information-dev"
    Evaluate $arm.cp $sizeTest "$($arm.dir)/size-test-diagnostic"
    Evaluate $arm.cp $infoTest "$($arm.dir)/information-test-diagnostic"
}

SaveJson ([ordered]@{
    status='complete'
    fixed_updates=500
    control_checkpoint_sha256=(Digest "$control/step000500.json")
    treatment_checkpoint_sha256=(Digest "$treatment/step000500.json")
    changed_variable='counterfactual_ranking_weight: 0 -> 0.1; margin fixed at 1.0'
    test_opened_before_run=$true
    development_cases_used_for_selection=$false
    deployment=$false
    capability_claim='evaluate grouped counterfactual transfer; do not infer reasoning from loss or overall accuracy alone'
}) "$run/summary.json"
& python -B -X utf8 scripts\summarize_reasoning_counterfactual_ranking.py --run-dir $run | Out-Null
if($LASTEXITCODE -ne 0) { throw 'Offline report aggregation failed.' }
