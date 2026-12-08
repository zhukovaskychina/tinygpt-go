param()
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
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
    RunModel @('eval-reasoning','-model',$Checkpoint,'-cases',$Cases,'-training',$train,'-persona',$persona,'-answer-format','proof','-tokens','64','-out',"$Prefix.raw.json") "$Prefix.eval.log"
    & python -B -X utf8 $scorer --manifest "$source/manifest.json" --cases $Cases --training $train --report "$Prefix.raw.json" --out "$Prefix.paired.json" > "$Prefix.score.log" 2>&1
    if($LASTEXITCODE -ne 0) { throw "Strict score failed; preserve and inspect $Prefix.score.log" }
}

$root='out/reasoning-expansion/size-pair-fields-micro-v1'
$binary='out/tinygpt-v3-loss.exe'
$source='data/reasoning-size-pair-fields/v1'
$train="$source/size/micro-train.proof.jsonl"
$dev="$source/size/dev.proof.jsonl"
$aux="$source/size/dev-shared.proof.jsonl"
$persona="$source/persona.json"
$scorer='scripts/score_size_pair_fields.py'
$failed="$root/scoring-wire-failure.json"
$failure=Get-Content -LiteralPath $failed -Raw | ConvertFrom-Json
$expected=@{
    $failed='7fb519389a1d2f909e38e89067c5cb88782beb0058a741b1a8c5774bad2eaa58'
    "$root/contract.json"='fab874ab39595fbd305365c2c34da8418d211d0c39f9f3d189a484d5b1ae3f61'
    "$root/step000500.json"='a91b60b7a903ef3dd2a5a5f76026735982f4fd0f22e3295e1cba8938ae4e3910'
    "$root/step000500.json.adam.json"='d4d047949cdea4cac664070e633c039b8c9657e4a98c8651939bc08e36d1beae'
    "$root/step000500.train.raw.json"='dc36575bf50250deba507b3dc776a34bbc80a48ac1ffe84e10a5b26827572e3f'
    "$root/step000500.train.score.log"='ae4d7412ac3be5ef7c95329ac563efd594d677dc656b0ac28f3128dcc1168c48'
    "$root/step000500.training.log"=''
    "$root/step000500.train.eval.log"=''
    "$root/step000500.training.contract.json"=''
    "$root/step000500.evaluation.contract.json"=''
    $binary='c7a13719102ad0cfffd3ee281bbe47bb78b23b5c69d0543cc16050d6fd578cd5'
    "$source/manifest.json"='6922caf6d692152c11e35bbd4ede9cb1fb9a8b1b8d9802ae2ee286e430790782'
    $train='a430cef027281028ee1e42eeb3928560b501477f5b6e757c0eb4687041a80c9c'
    $dev='24e30b6ff0b44fcb88408acbfa20eb329fdd9ba32be953bc0e8dc4ae34cd6044'
    $aux='c33facf57d9f131a3973d1f758af7b33e76f7ba541987c02a877b87a3d42ea1c'
    $persona='8dae5731fdfb71e57ea32a5ef701246f368c3659c3a8d72059a247d678f20888'
    'out/reasoning-expansion/gelu-control-v1/relu/size-direct-s42/step001000.json'='1f878456a764ce626e1fb0583d64cf610f6e0e159f314c850b505f369b9eed1c'
    $scorer='5cb9840df69834c2a96a093448db44b71469c78c69ecf1d1b941b202bed596e2'
    'scripts/test_score_size_pair_fields.py'='6da4ee941586a18daeb8fa2876825ece0c57da56449e7412f3f130c210ff108d'
    'scripts/_archive/2026-11-29-go-trainer/train-size-pair-fields-micro.ps1'='9ae186d7bf6cb97041c4f8e348d64ee472717c26a2d9011c6271cb120af6df2d'.Replace(' ','')
}
foreach($path in $expected.Keys) {
    if(-not (Test-Path -LiteralPath $path)) { throw "Missing pinned artifact: $path" }
    if($expected[$path] -and (Digest $path) -ne $expected[$path]) { throw "Pinned artifact changed: $path" }
}
foreach($name in @('step000500.train.paired.json','step000500.dev.raw.json','step000500.dev.paired.json','step001000.training.contract.json','step001000.json','step001000.json.adam.json','summary.json','recovery.contract.json')) {
    if(Test-Path -LiteralPath (Join-Path $root $name)) { throw "Recovery output already exists; refusing overwrite: $name" }
}
if($failure.completed_model_step -ne 500 -or $failure.repeat_first500_training -ne $false -or $failure.second_chunk_started -ne $false -or $failure.old_scorer_sha256 -ne 'd7c29bb7b6c9a9584dd8066fd607d7f58d69f51d940ea193e708e1cafe102089') { throw 'Wire-failure record does not describe the expected stopped run.' }
$state=Get-Content -LiteralPath "$root/step000500.json.adam.json" -Raw | ConvertFrom-Json
$payload=$state.payload
if($state.version -ne 2 -or $payload.step -ne 500 -or $payload.batch -ne 8 -or $payload.workers -ne 4 -or $payload.seed -ne 42 -or $payload.lr -ne .0003 -or $payload.decision_loss_share -ne .25 -or $payload.final_answer_weight -ne 1 -or $payload.checkpoint_sha256 -ne (Digest "$root/step000500.json") -or $payload.dataset_sha256 -ne (Digest $train) -or $payload.persona_sha256 -ne (Digest $persona)) { throw 'Saved Adam state does not match the exact 500-step contract.' }

$contractPath="$root/recovery.contract.json"
$contract=[ordered]@{
    utc=[DateTime]::UtcNow.ToString('o')
    purpose='Recover the interrupted micro diagnostic without repeating any model training or generation before step 500.'
    root_runner_hash_before='336255395c53956140f87379be3ef071dc02296d992298efe29251d3a988ec4a'
    root_runner_hash_after=(Digest 'scripts/_archive/2026-11-29-go-trainer/train-size-pair-fields-micro.ps1')
    old_scorer_hash_archived='d7c29bb7b6c9a9584dd8066fd607d7f58d69f51d940ea193e708e1cafe102089'
    current_scorer_hash=(Digest $scorer)
    scorer_tests_hash=(Digest 'scripts/test_score_size_pair_fields.py')
    original_failure_record_hash=(Digest $failed)
    original_step500_model_hash=(Digest "$root/step000500.json")
    original_step500_adam_hash=(Digest "$root/step000500.json.adam.json")
    original_step500_train_raw_hash=(Digest "$root/step000500.train.raw.json")
    original_first500_replayed=$false
    first_action='Strictly rescore the already-existing 96-row step500 train raw report.'
    subsequent_actions=@('Generate and score step500 dev24 once.','Resume the exact Adam state from step500 for 500 additional updates to step1000.','Evaluate step1000 train96 and dev24 with fixed full-vocabulary proof argmax64.','Evaluate fixed shared auxiliary192 once; do not select the checkpoint from it.','Do not launch the full course automatically.')
    advancement_gate='Only step1000 train all-fields-and-answer 96/96 qualifies to advance to a separate full course.'
    model_generation_count_before_resume=0
    sealed_test_opened=$false
}
SaveJson $contract $contractPath

# Re-score the already generated step500 raw output; do not call the model.
& python -B -X utf8 $scorer --manifest "$source/manifest.json" --cases $train --training $train --report "$root/step000500.train.raw.json" --out "$root/step000500.train.paired.json" > "$root/step000500.train.score.wire-fixed.log" 2>&1
if($LASTEXITCODE -ne 0) { throw 'Corrected scorer rejected the original step500 raw report; preserve recovery artifacts.' }
if((Digest "$root/step000500.train.raw.json") -ne $expected["$root/step000500.train.raw.json"]) { throw 'Original step500 raw report changed during scoring.' }

# Generate dev500 only after the corrected scorer accepted the preserved train raw.
Evaluate "$root/step000500.json" $dev "$root/step000500.dev"

# Continue the original optimization trajectory from the saved model and Adam state.
$step=1000
$checkpoint="$root/step001000.json"
$argsList=@('train-chat','-data',$train,'-persona',$persona,'-init',"$root/step000500.json",'-tokenizer-from-init','-dim','64','-layers','3','-batch','8','-workers','4','-lr','0.0003','-seed','42','-steps','500','-log-every','100','-save-every','0','-loss-samples','96','-final-answer-weight','1','-decision-loss-share','0.25','-save-state','-out',$checkpoint,'-resume-state',"$root/step000500.json.adam.json")
SaveJson @{utc=[DateTime]::UtcNow.ToString('o');target_step=$step;additional_steps=500;arguments=$argsList;exact_resume=$true;init_sha256=(Digest "$root/step000500.json");resume_state_sha256=(Digest "$root/step000500.json.adam.json");recovery_contract_sha256=(Digest $contractPath)} "$root/step001000.training.contract.json"
$env:GOMAXPROCS='8';$env:GOGC='200'
RunModel $argsList "$root/step001000.training.log"
$state=Get-Content -LiteralPath "$checkpoint.adam.json" -Raw | ConvertFrom-Json
$payload=$state.payload
if($state.version -ne 2 -or $payload.step -ne 1000 -or $payload.batch -ne 8 -or $payload.workers -ne 4 -or $payload.seed -ne 42 -or $payload.lr -ne .0003 -or $payload.decision_loss_share -ne .25 -or $payload.final_answer_weight -ne 1 -or $payload.checkpoint_sha256 -ne (Digest $checkpoint) -or $payload.dataset_sha256 -ne (Digest $train) -or $payload.persona_sha256 -ne (Digest $persona)) { throw 'Resumed checkpoint/Adam state does not match the exact 1000-step contract.' }
SaveJson @{utc=[DateTime]::UtcNow.ToString('o');step=1000;model_sha256=(Digest $checkpoint);adam_sha256=(Digest "$checkpoint.adam.json");protocol='proof full-vocabulary argmax64';rows=@(96,24);eligible_for_advancement=$true} "$root/step001000.evaluation.contract.json"
Evaluate $checkpoint $train "$root/step001000.train"
Evaluate $checkpoint $dev "$root/step001000.dev"
$trainScore=Get-Content -LiteralPath "$root/step001000.train.paired.json" -Raw | ConvertFrom-Json
$devScore=Get-Content -LiteralPath "$root/step001000.dev.paired.json" -Raw | ConvertFrom-Json
SaveJson @{utc=[DateTime]::UtcNow.ToString('o');step=1000;model_sha256=(Digest $checkpoint);rows=192;used_for_selection=$false} "$root/auxiliary.contract.json"
Evaluate $checkpoint $aux "$root/step001000.shared"
$auxScore=Get-Content -LiteralPath "$root/step001000.shared.paired.json" -Raw | ConvertFrom-Json
$passed=($trainScore.all_fields_and_answer[0] -eq 96 -and $trainScore.all_fields_and_answer[1] -eq 96)
SaveJson @{utc=[DateTime]::UtcNow.ToString('o');status='recovered-and-completed';fixed_final_step=1000;fixed_final_checkpoint=$checkpoint;micro_training_fit_passed=$passed;criterion='all fields and answer96/96 at verified step1000';step500_train_raw_rescored_without_model_call=$true;step500_dev_evaluated_once=$true;step1000_train=$trainScore;step1000_dev=$devScore;step1000_shared_auxiliary=$auxScore;full_course_started=$false;general_reasoning_proven=$false;sealed_test_opened=$false} "$root/summary.json"
Write-Output "Micro diagnostic recovery finished. Step1000 training fit gate: $passed. No full-course training or deployment started."

