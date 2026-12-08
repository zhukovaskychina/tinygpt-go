param([Parameter(Mandatory=$true)][string]$OutRoot)
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
Set-Location -LiteralPath $projectRoot
function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function SaveJson($Value,[string]$Path) {
    if(Test-Path -LiteralPath $Path) { throw "Preserve existing artifact: $Path" }
    $Value | ConvertTo-Json -Depth 15 | Set-Content -LiteralPath $Path -Encoding utf8
}
$target=[IO.Path]::GetFullPath((Join-Path $projectRoot $OutRoot))
if(-not $target.StartsWith($projectRoot+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase) -or (Test-Path -LiteralPath $target)) { throw 'Use a new output directory inside this project.' }
$binary='out/tinygpt-v3-loss.exe'
$source='data/reasoning-size-pair-fields/v1'
$train="$source/size/micro-train.proof.jsonl"
$dev="$source/size/dev.proof.jsonl"
$aux="$source/size/dev-shared.proof.jsonl"
$persona="$source/persona.json"
$initial='out/reasoning-expansion/gelu-control-v1/relu/size-direct-s42/step001000.json'
$scorer='scripts/score_size_pair_fields.py'
$expected=@{
    $binary='c7a13719102ad0cfffd3ee281bbe47bb78b23b5c69d0543cc16050d6fd578cd5'
    "$source/manifest.json"='6922caf6d692152c11e35bbd4ede9cb1fb9a8b1b8d9802ae2ee286e430790782'
    $train='a430cef027281028ee1e42eeb3928560b501477f5b6e757c0eb4687041a80c9c'
    $dev='24e30b6ff0b44fcb88408acbfa20eb329fdd9ba32be953bc0e8dc4ae34cd6044'
    $aux='c33facf57d9f131a3973d1f758af7b33e76f7ba541987c02a877b87a3d42ea1c'
    $persona='8dae5731fdfb71e57ea32a5ef701246f368c3659c3a8d72059a247d678f20888'
    $initial='1f878456a764ce626e1fb0583d64cf610f6e0e159f314c850b505f369b9eed1c'
    $scorer='5cb9840df69834c2a96a093448db44b71469c78c69ecf1d1b941b202bed596e2'
    'scripts/score_original_regression.py'='253f90f63fc68e241d75656f79e2742aeeb428b87bb1fed205c983b469e50a21'
}
foreach($p in $expected.Keys) { if((Digest $p) -ne $expected[$p]) { throw "Frozen input changed: $p" } }
foreach($p in @($PSCommandPath,'docs/reasoning-size-pair-fields-plan.md','docs/reasoning-size-pair-fields-data-review.md','docs/reasoning-size-pair-fields-scoring-review.md','out/reasoning-expansion/size-pair-fields-baseline.json')) { $expected[$p]=Digest $p }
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
New-Item -ItemType Directory -Path $target | Out-Null
Copy-Item -LiteralPath docs/reasoning-size-pair-fields-plan.md -Destination (Join-Path $target 'plan.prelaunch.md')
SaveJson ([ordered]@{purpose='96-question fields fitting diagnostic, not a generalization pass';utc=[DateTime]::UtcNow.ToString('o');parent_pid=$PID;sha256=$expected;seed=42;batch=8;workers=4;lr=.0003;decision_loss_share=.25;max_steps=1000;checkpoint_steps=@(500,1000);only_advancement_step=1000;only_advancement_criterion='micro all fields and answer96/96; final Adam step1000 verified';initial_has_prior_full_direct_training=$true;initial_direct_micro_correct=@(91,96);initial_direct_dev_correct=@(20,24);new_protocol_initial_content_same_text_correct=@(0,96);dev_used_for_selection=$false;aux_used_for_selection=$false;sealed_test_opened=$false}) (Join-Path $target 'contract.json')
$env:GOMAXPROCS='8';$env:GOGC='200'
$last=$initial
$phases=@()
foreach($step in @(500,1000)) {
    $checkpoint=Join-Path $target ('step{0:D6}.json' -f $step)
    $argsList=@('train-chat','-data',$train,'-persona',$persona,'-init',$last,'-tokenizer-from-init','-dim','64','-layers','3','-batch','8','-workers','4','-lr','0.0003','-seed','42','-steps','500','-log-every','100','-save-every','0','-loss-samples','96','-final-answer-weight','1','-decision-loss-share','0.25','-save-state','-out',$checkpoint)
    if($step -eq 1000) { $argsList+=@('-resume-state',"$last.adam.json") }
    SaveJson @{utc=[DateTime]::UtcNow.ToString('o');target_step=$step;arguments=$argsList;diagnostic_only=($step -eq 500);init_sha256=(Digest $last)} (Join-Path $target ('step{0:D6}.training.contract.json' -f $step))
    RunModel $argsList (Join-Path $target ('step{0:D6}.training.log' -f $step))
    $state=Get-Content -LiteralPath "$checkpoint.adam.json" -Raw | ConvertFrom-Json
    $s=$state.payload
    if($state.version -ne 2 -or $s.step -ne $step -or $s.batch -ne 8 -or $s.workers -ne 4 -or $s.seed -ne 42 -or $s.lr -ne .0003 -or $s.decision_loss_share -ne .25 -or $s.final_answer_weight -ne 1 -or $s.checkpoint_sha256 -ne (Digest $checkpoint) -or $s.dataset_sha256 -ne (Digest $train) -or $s.persona_sha256 -ne (Digest $persona)) { throw 'Checkpoint/Adam step or binding mismatch.' }
    SaveJson @{utc=[DateTime]::UtcNow.ToString('o');step=$step;model_sha256=(Digest $checkpoint);adam_sha256=(Digest "$checkpoint.adam.json");protocol='proof full-vocabulary argmax64';rows=@(96,24);eligible_for_advancement=($step -eq 1000)} (Join-Path $target ('step{0:D6}.evaluation.contract.json' -f $step))
    $prefix=Join-Path $target ('step{0:D6}' -f $step)
    Evaluate $checkpoint $train "$prefix.train"
    Evaluate $checkpoint $dev "$prefix.dev"
    $trainScore=Get-Content -LiteralPath "$prefix.train.paired.json" -Raw | ConvertFrom-Json
    $devScore=Get-Content -LiteralPath "$prefix.dev.paired.json" -Raw | ConvertFrom-Json
    $phases+=@(@{step=$step;train_final=$trainScore.accuracy;train_full_chain=$trainScore.all_fields_and_answer;dev_final=$devScore.accuracy;dev_full_chain=$devScore.all_fields_and_answer;diagnostic_only=($step -eq 500)})
    $last=$checkpoint
}
# The final checkpoint is fixed independently of development or auxiliary scores.
SaveJson @{utc=[DateTime]::UtcNow.ToString('o');step=1000;model_sha256=(Digest $last);rows=192;used_for_selection=$false} (Join-Path $target 'auxiliary.contract.json')
Evaluate $last $aux (Join-Path $target 'step001000.shared')
$passed=($trainScore.all_fields_and_answer[0] -eq 96 -and $trainScore.all_fields_and_answer[1] -eq 96)
SaveJson @{utc=[DateTime]::UtcNow.ToString('o');status='complete';fixed_final_step=1000;fixed_final_checkpoint=$last;micro_training_fit_passed=$passed;criterion='all fields and answer96/96 at verified step1000';phases=$phases;full_course_started=$false;general_reasoning_proven=$false;sealed_test_opened=$false} (Join-Path $target 'summary.json')
Write-Output "Micro diagnostic finished. Training fit gate: $passed. No full-course training or deployment started."

