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
    $jobs=@(Get-CimInstance Win32_Process | Where-Object { $_.Name -in @('tinygpt-v3-loss.exe','tinygpt-gelu.exe','tinygpt.test.exe') })
    if($jobs.Count -ge 2) { throw 'Both research model slots are occupied.' }
    & $binary @Arguments > $Log 2>&1
    if($LASTEXITCODE -ne 0) { throw "Model call failed; preserve and inspect $Log" }
}
function Evaluate([string]$Checkpoint,[string]$Cases,[string]$Training,[string]$Prefix) {
    RunModel @('eval-reasoning','-model',$Checkpoint,'-cases',$Cases,'-training',$Training,'-persona',$persona,'-answer-format','proof','-tokens','64','-out',"$Prefix.raw.json") "$Prefix.eval.log"
}

$run='out/reasoning-expansion/v4-all-kinds-coverage-v1'
if(Test-Path -LiteralPath $run) { throw 'Preserve existing output; choose a fresh run id.' }
$binary='out/tinygpt-v3-loss.exe'
$init='out/reasoning-4k.json'
$matchedControl='out/reasoning-expansion/original-33-output-target-pair-v1/proof/step000500.json'
$data='data/reasoning-expansion/v4-all-kinds-v2'
$mergeManifest="$data/combined-train-manifest.json"
$train="$data/combined-train.proof.jsonl"
$persona='data/persona/rabbit.json'
$oldTrain='data/reasoning-expansion/original-33-replay-v1/train.proof.jsonl'
$sizeCases="$data/size-test.proof.jsonl"
$infoCases="$data/information-test.proof.jsonl"
$oldSize='data/reasoning-expansion/v2/size-test.proof.jsonl'
$oldInfo='data/reasoning-expansion/v2/information-test.proof.jsonl'
$expected=@{
    $binary='c7a13719102ad0cfffd3ee281bbe47bb78b23b5c69d0543cc16050d6fd578cd5'
    $init='3f1f869504750bdf11b2601f4049ca21ae21dffbc2ac847b6367670715c157dc'
    $matchedControl='2f82ae4f3b498ee7473b74101720dcad620aa8d59c77764de5a67ea5ee89ca01'
    $oldTrain='db8b48a08a1335b5939e389e96a763dd4f3f4ebe1abe159bfcb8fa6e28911f17'
    "$data/manifest.json"=''
    $mergeManifest=''
    $train='8516d229fa7f39aeccaa15ace94e317c314818c4db8d4cece9f89d5cbcc44efd'
    $persona='14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51'
}
foreach($path in $expected.Keys) {
    if(-not (Test-Path -LiteralPath $path)) { throw "Missing pinned artifact: $path" }
    if($expected[$path] -and (Digest $path) -ne $expected[$path]) { throw "Pinned artifact changed: $path" }
}

$manifest=Get-Content -LiteralPath $mergeManifest -Raw | ConvertFrom-Json
if($manifest.output.rows -ne 4032 -or $manifest.disjoint_counterfactual_groups_across_train_dev_test -ne $true) { throw 'Combined-data audit prerequisite failed.' }
$modelContract=Get-Content -LiteralPath 'out/reasoning-expansion/original-33-output-target-pair-v1/contract.json' -Raw | ConvertFrom-Json
if($modelContract.steps -ne 500 -or $modelContract.seed -ne 42 -or $modelContract.batch -ne 8 -or $modelContract.lr -ne 0.0008 -or $modelContract.final_answer_weight -ne 1 -or $modelContract.decision_loss_share -ne 0) { throw 'Matched-control contract is not the required 500-step configuration.' }

New-Item -ItemType Directory -Path $run | Out-Null
$argsList=@('train-chat','-data',$train,'-persona',$persona,'-init',$init,'-tokenizer-from-init','-dim','64','-layers','3','-batch','8','-workers','4','-lr','0.0008','-seed','42','-steps','500','-log-every','100','-save-every','0','-loss-samples','96','-final-answer-weight','1','-decision-loss-share','0','-save-state','-out',"$run/step000500.json")
SaveJson ([ordered]@{
    created_utc=[DateTime]::UtcNow.ToString('o')
    intervention='training coverage only: replace 4000 original proof rows with 4032 proof rows (2016 per task) balanced over four predeclared difficulty kinds'
    control_model='out/reasoning-expansion/original-33-output-target-pair-v1/proof/step000500.json'
    control_checkpoint_sha256=(Digest $matchedControl)
    initial_checkpoint=$init
    initial_checkpoint_sha256=(Digest $init)
    binary_sha256=(Digest $binary)
    architecture='3 layers / 64 dim / 4 heads / vocabulary 649 / context 4096'
    training_file=$train
    training_file_sha256=(Digest $train)
    training_merge_manifest_sha256=(Digest $mergeManifest)
    generator_manifest_sha256=(Digest "$data/manifest.json")
    persona_sha256=(Digest $persona)
    original_train_sha256=(Digest $oldTrain)
    updates=500
    batch=8
    workers=4
    seed=42
    learning_rate=0.0008
    optimizer='fresh Adam'
    final_answer_weight=1
    decision_loss_share=0
    target='same generic proof target; no output format change'
    sampling='same task-category-balanced sampler as matched control'
    test_policy='fixed endpoint; no selection; fresh v4 holdout evaluated once; old public v2 cases are regression only'
    runtime_solver=$false
    model_deployment=$false
}) "$run/contract.json"
SaveJson @{created_utc=[DateTime]::UtcNow.ToString('o');arguments=$argsList;source_contract_sha256=(Digest "$run/contract.json")} "$run/training.contract.json"

$env:GOMAXPROCS='8'; $env:GOGC='200'
Evaluate $matchedControl $sizeCases $oldTrain "$run/control-size-holdout"
Evaluate $matchedControl $infoCases $oldTrain "$run/control-information-holdout"
RunModel $argsList "$run/train.log"
$state=Get-Content -LiteralPath "$run/step000500.json.adam.json" -Raw | ConvertFrom-Json
$sp=$state.payload
if($state.version -ne 2 -or $sp.step -ne 500 -or $sp.batch -ne 8 -or $sp.workers -ne 4 -or $sp.seed -ne 42 -or $sp.lr -ne .0008 -or $sp.final_answer_weight -ne 1 -or $sp.decision_loss_share -ne 0 -or $sp.checkpoint_sha256 -ne (Digest "$run/step000500.json") -or $sp.dataset_sha256 -ne (Digest $train) -or $sp.persona_sha256 -ne (Digest $persona)) { throw 'The 500-step checkpoint/Adam state failed verification.' }
Evaluate "$run/step000500.json" $sizeCases $train "$run/treatment-size-holdout"
Evaluate "$run/step000500.json" $infoCases $train "$run/treatment-information-holdout"
Evaluate "$run/step000500.json" $oldSize $train "$run/treatment-size-old-public-regression"
Evaluate "$run/step000500.json" $oldInfo $train "$run/treatment-information-old-public-regression"

$summary=[ordered]@{
    status='complete'
    fixed_final_step=500
    checkpoint='out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json'
    checkpoint_sha256=(Digest "$run/step000500.json")
    adam_sha256=(Digest "$run/step000500.json.adam.json")
    control_size_holdout="$run/control-size-holdout.raw.json"
    control_information_holdout="$run/control-information-holdout.raw.json"
    treatment_size_holdout="$run/treatment-size-holdout.raw.json"
    treatment_information_holdout="$run/treatment-information-holdout.raw.json"
    treatment_size_old_public_regression="$run/treatment-size-old-public-regression.raw.json"
    treatment_information_old_public_regression="$run/treatment-information-old-public-regression.raw.json"
    dev_used_for_selection=$false
    sealed_test_opened=$true
    deployment=$false
    capability_claim='not yet determined; see raw grouped scores'
}
SaveJson $summary "$run/summary.json"
Write-Output "All-kinds coverage intervention finished at fixed step 500. Inspect holdout group and per-depth scores; model not deployed."
