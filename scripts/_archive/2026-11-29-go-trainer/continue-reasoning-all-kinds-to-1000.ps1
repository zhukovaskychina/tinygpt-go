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

$parent='out/reasoning-expansion/v4-all-kinds-coverage-v1'
$run='out/reasoning-expansion/v4-all-kinds-1000-step-v1'
$binary='out/tinygpt-v3-loss.exe'
$checkpoint="$parent/step000500.json"
$adam="$checkpoint.adam.json"
$data='data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl'
$persona='data/persona/rabbit.json'
$sizeCases='data/reasoning-expansion/v4-all-kinds-v2/size-test.proof.jsonl'
$infoCases='data/reasoning-expansion/v4-all-kinds-v2/information-test.proof.jsonl'
$sizeDev='data/reasoning-expansion/v4-all-kinds-v2/size-dev.proof.jsonl'
$infoDev='data/reasoning-expansion/v4-all-kinds-v2/information-dev.proof.jsonl'

if(Test-Path -LiteralPath $run) { throw 'Preserve existing output; choose a fresh run id.' }
$expected=@{
    $binary='c7a13719102ad0cfffd3ee281bbe47bb78b23b5c69d0543cc16050d6fd578cd5'
    $checkpoint=''
    $adam=''
    $data='8516d229fa7f39aeccaa15ace94e317c314818c4db8d4cece9f89d5cbcc44efd'
    $persona='14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51'
}
foreach($path in $expected.Keys) {
    if(-not (Test-Path -LiteralPath $path)) { throw "Missing pinned artifact: $path" }
    if($expected[$path] -and (Digest $path) -ne $expected[$path]) { throw "Pinned artifact changed: $path" }
}
$state=Get-Content -LiteralPath $adam -Raw | ConvertFrom-Json
$sp=$state.payload
if($state.version -ne 2 -or $sp.step -ne 500 -or $sp.batch -ne 8 -or $sp.workers -ne 4 -or $sp.seed -ne 42 -or $sp.lr -ne .0008 -or $sp.final_answer_weight -ne 1 -or $sp.decision_loss_share -ne 0 -or $sp.checkpoint_sha256 -ne (Digest $checkpoint) -or $sp.dataset_sha256 -ne (Digest $data) -or $sp.persona_sha256 -ne (Digest $persona)) { throw 'The 500-step checkpoint/Adam/data contract failed verification.' }

New-Item -ItemType Directory -Path $run | Out-Null
$argsList=@('train-chat','-data',$data,'-persona',$persona,'-init',$checkpoint,'-tokenizer-from-init','-resume-state',$adam,'-dim','64','-layers','3','-batch','8','-workers','4','-lr','0.0008','-seed','42','-steps','500','-log-every','100','-save-every','0','-loss-samples','96','-final-answer-weight','1','-decision-loss-share','0','-save-state','-out',"$run/step001000.json")
SaveJson ([ordered]@{
    created_utc=[DateTime]::UtcNow.ToString('o')
    intervention='additional 500 updates only: exact Adam/sampler continuation from all-kinds coverage step 500 to step 1000'
    initial_checkpoint=$checkpoint
    initial_checkpoint_sha256=(Digest $checkpoint)
    initial_adam_state_sha256=(Digest $adam)
    binary_sha256=(Digest $binary)
    architecture='3 layers / 64 dim / 4 heads / vocabulary 649 / context 4096'
    training_file=$data
    training_file_sha256=(Digest $data)
    persona_sha256=(Digest $persona)
    total_step_before=500
    additional_updates=500
    total_step_after=1000
    batch=8
    workers=4
    seed=42
    learning_rate=0.0008
    optimizer='exact Adam and sampler continuation; no reset'
    final_answer_weight=1
    decision_loss_share=0
    target='unchanged generic proof target'
    sampling='unchanged category-balanced sampler; exact RNG state resumed'
    evaluation='v4 dev and previously opened v4 diagnostic test; no blind-test claim'
    runtime_solver=$false
    model_deployment=$false
}) "$run/contract.json"
SaveJson @{created_utc=[DateTime]::UtcNow.ToString('o');arguments=$argsList;source_contract_sha256=(Digest "$run/contract.json")} "$run/training.contract.json"

$env:GOMAXPROCS='8'; $env:GOGC='200'
RunModel $argsList "$run/train.log"
$finalState=Get-Content -LiteralPath "$run/step001000.json.adam.json" -Raw | ConvertFrom-Json
$fp=$finalState.payload
if($finalState.version -ne 2 -or $fp.step -ne 1000 -or $fp.batch -ne 8 -or $fp.workers -ne 4 -or $fp.seed -ne 42 -or $fp.lr -ne .0008 -or $fp.final_answer_weight -ne 1 -or $fp.decision_loss_share -ne 0 -or $fp.checkpoint_sha256 -ne (Digest "$run/step001000.json") -or $fp.dataset_sha256 -ne (Digest $data) -or $fp.persona_sha256 -ne (Digest $persona)) { throw 'The 1000-step checkpoint/Adam state failed verification.' }

RunModel @('eval-reasoning','-model',"$run/step001000.json",'-cases',$sizeDev,'-training',$data,'-persona',$persona,'-answer-format','proof','-tokens','64','-out',"$run/size-dev.raw.json") "$run/size-dev.eval.log"
RunModel @('eval-reasoning','-model',"$run/step001000.json",'-cases',$infoDev,'-training',$data,'-persona',$persona,'-answer-format','proof','-tokens','64','-out',"$run/information-dev.raw.json") "$run/information-dev.eval.log"
RunModel @('eval-reasoning','-model',"$run/step001000.json",'-cases',$sizeCases,'-training',$data,'-persona',$persona,'-answer-format','proof','-tokens','64','-out',"$run/size-test-diagnostic.raw.json") "$run/size-test-diagnostic.eval.log"
RunModel @('eval-reasoning','-model',"$run/step001000.json",'-cases',$infoCases,'-training',$data,'-persona',$persona,'-answer-format','proof','-tokens','64','-out',"$run/information-test-diagnostic.raw.json") "$run/information-test-diagnostic.eval.log"

SaveJson ([ordered]@{
    status='complete'
    fixed_final_step=1000
    checkpoint="$run/step001000.json"
    checkpoint_sha256=(Digest "$run/step001000.json")
    adam_sha256=(Digest "$run/step001000.json.adam.json")
    scores=@{
        size_dev="$run/size-dev.raw.json"
        information_dev="$run/information-dev.raw.json"
        size_test_diagnostic="$run/size-test-diagnostic.raw.json"
        information_test_diagnostic="$run/information-test-diagnostic.raw.json"
    }
    test_opened_before_this_continuation=$true
    deployment=$false
    capability_claim='not yet determined; inspect all class, format, counterfactual-group, and complete-cohort metrics'
}) "$run/summary.json"
