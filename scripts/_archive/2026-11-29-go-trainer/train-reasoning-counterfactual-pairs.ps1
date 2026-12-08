param()
$ErrorActionPreference='Stop'
$root=Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
Set-Location -LiteralPath $root
function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function SaveJson($Value,[string]$Path) {
    if(Test-Path -LiteralPath $Path) { throw "Preserve existing artifact: $Path" }
    $Value | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $Path -Encoding utf8
}
function RunModel([string[]]$Arguments,[string]$Log) {
    $jobs=@(Get-CimInstance Win32_Process | Where-Object { $_.Name -in @('tinygpt-v3-pair-sampler.exe','tinygpt-v3-loss.exe','tinygpt-gelu.exe','tinygpt.test.exe') })
    if($jobs.Count -ge 2) { throw 'Both research model slots are occupied.' }
    & $binary @Arguments > $Log 2>&1
    if($LASTEXITCODE -ne 0) { throw "Model call failed; preserve and inspect $Log" }
}
function Evaluate([string]$Checkpoint,[string]$Cases,[string]$Prefix) {
    RunModel @('eval-reasoning','-model',$Checkpoint,'-cases',$Cases,'-training',$train,'-persona',$persona,'-answer-format','proof','-tokens','64','-out',"$Prefix.raw.json") "$Prefix.eval.log"
}

$run='out/reasoning-expansion/original-33-paired-sampler-v1'
if(Test-Path -LiteralPath $run) { throw 'Preserve existing output; choose a fresh run id.' }
$binary='out/tinygpt-v3-pair-sampler.exe'
$init='out/reasoning-4k.json'
$control='out/reasoning-expansion/original-33-output-target-pair-v1/proof/step000500.json'
$train='data/reasoning-expansion/original-33-replay-v1/train.proof.jsonl'
$persona='data/persona/rabbit.json'
$dev='data/reasoning-expansion/v4-all-kinds-v2'
$sizeDev="$dev/size-test.proof.jsonl"
$infoDev="$dev/information-test.proof.jsonl"
$oldSize='data/reasoning-expansion/v2/size-test.proof.jsonl'
$oldInfo='data/reasoning-expansion/v2/information-test.proof.jsonl'
$expected=@{
    $binary='45575ef90689f3a186a7f69a63cc85116a94a6143679395c2e716ae1e40cf630'
    $init='3f1f869504750bdf11b2601f4049ca21ae21dffbc2ac847b6367670715c157dc'
    $control='2f82ae4f3b498ee7473b74101720dcad620aa8d59c77764de5a67ea5ee89ca01'
    $train='db8b48a08a1335b5939e389e96a763dd4f3f4ebe1abe159bfcb8fa6e28911f17'
    $persona='14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51'
    "$dev/manifest.json"=''
}
foreach($path in $expected.Keys) {
    if(-not (Test-Path -LiteralPath $path)) { throw "Missing pinned artifact: $path" }
    if($expected[$path] -and (Digest $path) -ne $expected[$path]) { throw "Pinned artifact changed: $path" }
}
$controlContract=Get-Content 'out/reasoning-expansion/original-33-output-target-pair-v1/contract.json' -Raw | ConvertFrom-Json
if($controlContract.steps -ne 500 -or $controlContract.seed -ne 42 -or $controlContract.batch -ne 8 -or $controlContract.workers -ne 4 -or $controlContract.lr -ne 0.0008 -or $controlContract.final_answer_weight -ne 1 -or $controlContract.decision_loss_share -ne 0) { throw 'Matched control uses a different training setup.' }

New-Item -ItemType Directory -Path $run | Out-Null
$argsList=@('train-chat','-data',$train,'-persona',$persona,'-init',$init,'-tokenizer-from-init','-dim','64','-layers','3','-batch','8','-workers','4','-lr','0.0008','-seed','42','-steps','500','-log-every','100','-save-every','0','-loss-samples','96','-final-answer-weight','1','-decision-loss-share','0','-sample-counterfactual-pairs','-save-state','-out',"$run/step000500.json")
SaveJson ([ordered]@{
    created_utc=[DateTime]::UtcNow.ToString('o')
    intervention='sampling only: every pair in a batch shares category and final question text but has different gold answers'
    initial_checkpoint=$init
    initial_checkpoint_sha256=(Digest $init)
    matched_control=$control
    matched_control_sha256=(Digest $control)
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
    optimizer='fresh Adam'
    final_answer_weight=1
    decision_loss_share=0
    target='same original proof target'
    sampler='counterfactual-pair-balanced-v1; category -> shared final question -> two distinct labels -> one row per label'
    paired_question_keys_expected=548
    test_policy='v4 synthetic heldout was previously opened and is development/diagnostic only; v2 public cases are historical regression'
    dev_used_for_selection=$false
    deployment=$false
}) "$run/contract.json"
SaveJson @{created_utc=[DateTime]::UtcNow.ToString('o');arguments=$argsList;contract_sha256=(Digest "$run/contract.json")} "$run/training.contract.json"
$env:GOMAXPROCS='8'; $env:GOGC='200'
RunModel $argsList "$run/train.log"
$log=Get-Content "$run/train.log" -Raw
if($log -notmatch 'sampling_mode=counterfactual-pair-balanced-v1 categories=8 counterfactual_questions=548 paired_examples_per_update=8') { throw 'The actual training pair index differs from its preflight audit.' }
$state=Get-Content -LiteralPath "$run/step000500.json.adam.json" -Raw | ConvertFrom-Json
$sp=$state.payload
if($state.version -ne 4 -or $sp.step -ne 500 -or $sp.batch -ne 8 -or $sp.workers -ne 4 -or $sp.seed -ne 42 -or $sp.lr -ne .0008 -or $sp.final_answer_weight -ne 1 -or $sp.decision_loss_share -ne 0 -or $sp.sampling_mode -ne 'counterfactual-pair-balanced-v1' -or $sp.checkpoint_sha256 -ne (Digest "$run/step000500.json") -or $sp.dataset_sha256 -ne (Digest $train) -or $sp.persona_sha256 -ne (Digest $persona)) { throw 'Pair-sampler checkpoint or Adam state failed verification.' }
Evaluate "$run/step000500.json" $sizeDev "$run/size-v4-dev-diagnostic"
Evaluate "$run/step000500.json" $infoDev "$run/information-v4-dev-diagnostic"
Evaluate "$run/step000500.json" $oldSize "$run/size-v2-public-regression"
Evaluate "$run/step000500.json" $oldInfo "$run/information-v2-public-regression"
SaveJson ([ordered]@{
    status='complete'
    fixed_step=500
    checkpoint='out/reasoning-expansion/original-33-paired-sampler-v1/step000500.json'
    checkpoint_sha256=(Digest "$run/step000500.json")
    adam_sha256=(Digest "$run/step000500.json.adam.json")
    results=@("$run/size-v4-dev-diagnostic.raw.json","$run/information-v4-dev-diagnostic.raw.json","$run/size-v2-public-regression.raw.json","$run/information-v2-public-regression.raw.json")
    dev_used_for_selection=$false
    deployment=$false
    capability_claim='not determined until grouped and per-task reports are compared'
}) "$run/summary.json"
Write-Output 'Paired counterfactual sampler finished at the fixed 500-step endpoint; inspect scores before any further action.'
