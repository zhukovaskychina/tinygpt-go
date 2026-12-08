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
function Evaluate([string]$Checkpoint,[string]$Cases,[string]$Prefix) {
    $evaluationArguments=[string[]]@('eval-reasoning','-model',$Checkpoint,'-cases',$Cases,'-training',$train,'-persona',$persona,'-answer-format','proof','-tokens','64','-out',"$Prefix.raw.json")
    RunModel $evaluationArguments "$Prefix.eval.log"
}

$parent='out/reasoning-expansion/v4-all-kinds-1000-step-v1'
$run='out/reasoning-expansion/v4-all-kinds-2000-step-v1'
$binary='out/tinygpt-v3-loss.exe'
$checkpoint="$parent/step001000.json"
$adam="$checkpoint.adam.json"
$data='data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl'
$persona='data/persona/rabbit.json'
$dataRoot='data/reasoning-expansion/v4-all-kinds-v2'
$sizeDev="$dataRoot/size-dev.proof.jsonl"
$infoDev="$dataRoot/information-dev.proof.jsonl"
$sizeTest="$dataRoot/size-test.proof.jsonl"
$infoTest="$dataRoot/information-test.proof.jsonl"

if(Test-Path -LiteralPath $run) { throw 'Preserve existing output; choose a fresh run id.' }
$expected=@{
    $binary='c7a13719102ad0cfffd3ee281bbe47bb78b23b5c69d0543cc16050d6fd578cd5'
    $checkpoint='7e985d08fea0d0edee9ebb006af25e903817a5c70ee4119c0303189d63357e4e'
    $adam='00d119c51b279a4ac34935f957418b0e06ef16567bf713653f2b03e74d20a561'
    $data='8516d229fa7f39aeccaa15ace94e317c314818c4db8d4cece9f89d5cbcc44efd'
    $persona='14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51'
}
foreach($path in $expected.Keys) {
    if(-not (Test-Path -LiteralPath $path)) { throw "Missing pinned artifact: $path" }
    if((Digest $path) -ne $expected[$path]) { throw "Pinned artifact changed: $path" }
}
$state=Get-Content -LiteralPath $adam -Raw | ConvertFrom-Json
$sp=$state.payload
if($state.version -ne 2 -or $sp.step -ne 1000 -or $sp.batch -ne 8 -or $sp.workers -ne 4 -or $sp.seed -ne 42 -or $sp.lr -ne .0008 -or $sp.final_answer_weight -ne 1 -or $sp.decision_loss_share -ne 0 -or $sp.checkpoint_sha256 -ne (Digest $checkpoint) -or $sp.dataset_sha256 -ne (Digest $data) -or $sp.persona_sha256 -ne (Digest $persona)) { throw 'The 1000-step checkpoint/Adam/data contract failed verification.' }

New-Item -ItemType Directory -Path $run | Out-Null
$argsList=@('train-chat','-data',$data,'-persona',$persona,'-init',$checkpoint,'-tokenizer-from-init','-resume-state',$adam,'-dim','64','-layers','3','-batch','8','-workers','4','-lr','0.0008','-seed','42','-steps','1000','-log-every','100','-save-every','0','-loss-samples','96','-final-answer-weight','1','-decision-loss-share','0','-save-state','-out',"$run/step002000.json")
SaveJson ([ordered]@{
    created_utc=[DateTime]::UtcNow.ToString('o')
    intervention='additional updates only: exact Adam/sampler continuation from all-kinds coverage step1000 to step2000'
    initial_checkpoint=$checkpoint
    initial_checkpoint_sha256=(Digest $checkpoint)
    initial_adam_sha256=(Digest $adam)
    binary_sha256=(Digest $binary)
    architecture='3 layers / 64 dim / 4 heads / vocabulary 649 / context 4096'
    training_file=$data
    training_file_sha256=(Digest $data)
    persona_sha256=(Digest $persona)
    initial_step=1000
    additional_updates=1000
    final_step=2000
    batch=8
    workers=4
    seed=42
    learning_rate=0.0008
    optimizer='exact Adam and sampler continuation'
    final_answer_weight=1
    decision_loss_share=0
    target='unchanged generic proof target'
    sampling='unchanged category-balanced sampler; exact RNG state resumed'
    evaluation='v4 dev and previously opened v4 diagnostic test only; no blind-test claim'
    test_used_for_selection=$false
    runtime_solver=$false
    deployment=$false
}) "$run/contract.json"
SaveJson @{created_utc=[DateTime]::UtcNow.ToString('o');arguments=$argsList;contract_sha256=(Digest "$run/contract.json")} "$run/training.contract.json"
$env:GOMAXPROCS='8'; $env:GOGC='200'
RunModel $argsList "$run/train.log"
$finalState=Get-Content -LiteralPath "$run/step002000.json.adam.json" -Raw | ConvertFrom-Json
$fp=$finalState.payload
if($finalState.version -ne 2 -or $fp.step -ne 2000 -or $fp.batch -ne 8 -or $fp.workers -ne 4 -or $fp.seed -ne 42 -or $fp.lr -ne .0008 -or $fp.final_answer_weight -ne 1 -or $fp.decision_loss_share -ne 0 -or $fp.checkpoint_sha256 -ne (Digest "$run/step002000.json") -or $fp.dataset_sha256 -ne (Digest $data) -or $fp.persona_sha256 -ne (Digest $persona)) { throw 'The 2000-step checkpoint/Adam state failed verification.' }
Evaluate "$run/step002000.json" $sizeDev "$run/size-dev"
Evaluate "$run/step002000.json" $infoDev "$run/information-dev"
Evaluate "$run/step002000.json" $sizeTest "$run/size-test-diagnostic"
Evaluate "$run/step002000.json" $infoTest "$run/information-test-diagnostic"
SaveJson ([ordered]@{
    status='complete'
    final_step=2000
    checkpoint_sha256=(Digest "$run/step002000.json")
    adam_sha256=(Digest "$run/step002000.json.adam.json")
    reports=@("$run/size-dev.raw.json","$run/information-dev.raw.json","$run/size-test-diagnostic.raw.json","$run/information-test-diagnostic.raw.json")
    diagnostic_test_previously_opened=$true
    test_used_for_selection=$false
    deployment=$false
    capability_claim='inspect fact-conditioned answers, format, class slices and complete counterfactual groups before deciding whether extra updates helped'
}) "$run/summary.json"
& python -B -X utf8 scripts\summarize_reasoning_step_continuation.py --out "$run/analysis.json" | Out-Null
if($LASTEXITCODE -ne 0) { throw 'Offline continuation aggregation failed.' }
