param()
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
Set-Location -LiteralPath $projectRoot
function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function SaveJson($Value,[string]$Path) {
    if(Test-Path -LiteralPath $Path) { throw "Preserve existing artifact: $Path" }
    $Value | ConvertTo-Json -Depth 15 | Set-Content -LiteralPath $Path -Encoding utf8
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

$run='out/reasoning-expansion/size-pair-fields-micro-extension-v1'
if(Test-Path -LiteralPath $run) { throw 'Preserve existing extension output; choose a fresh run id.' }
$binary='out/tinygpt-v3-loss.exe'
$source='data/reasoning-size-pair-fields/v1'
$train="$source/size/micro-train.proof.jsonl"
$dev="$source/size/dev.proof.jsonl"
$aux="$source/size/dev-shared.proof.jsonl"
$persona="$source/persona.json"
$scorer='scripts/score_size_pair_fields.py'
$parent='out/reasoning-expansion/size-pair-fields-micro-v1'
$expected=@{
    $binary='c7a13719102ad0cfffd3ee281bbe47bb78b23b5c69d0543cc16050d6fd578cd5'
    $train='a430cef027281028ee1e42eeb3928560b501477f5b6e757c0eb4687041a80c9c'
    $dev='24e30b6ff0b44fcb88408acbfa20eb329fdd9ba32be953bc0e8dc4ae34cd6044'
    $aux='c33facf57d9f131a3973d1f758af7b33e76f7ba541987c02a877b87a3d42ea1c'
    $persona='8dae5731fdfb71e57ea32a5ef701246f368c3659c3a8d72059a247d678f20888'
    $scorer='5cb9840df69834c2a96a093448db44b71469c78c69ecf1d1b941b202bed596e2'
    "$parent/step001000.json"='66098fa8429565df5b41238989b728aff85e575e7809f1f25fa2adf9cf070cd4'
    "$parent/step001000.json.adam.json"='9519f13a93a0928b5657bda67242e6b4f93526c1ddd61ac6c60034b033a14b17'
    "$parent/summary.json"=''
}
foreach($path in $expected.Keys) {
    if(-not (Test-Path -LiteralPath $path)) { throw "Missing pinned artifact: $path" }
    if($expected[$path] -and (Digest $path) -ne $expected[$path]) { throw "Pinned artifact changed: $path" }
}
$state=Get-Content -LiteralPath "$parent/step001000.json.adam.json" -Raw | ConvertFrom-Json
$sp=$state.payload
if($state.version -ne 2 -or $sp.step -ne 1000 -or $sp.batch -ne 8 -or $sp.workers -ne 4 -or $sp.seed -ne 42 -or $sp.lr -ne .0003 -or $sp.decision_loss_share -ne .25 -or $sp.final_answer_weight -ne 1 -or $sp.checkpoint_sha256 -ne (Digest "$parent/step001000.json") -or $sp.dataset_sha256 -ne (Digest $train) -or $sp.persona_sha256 -ne (Digest $persona)) { throw 'The saved 1000-step optimizer state does not match the fixed training contract.' }
New-Item -ItemType Directory -Path $run | Out-Null
$contractPath="$run/contract.json"
SaveJson ([ordered]@{
    utc=[DateTime]::UtcNow.ToString('o')
    purpose='Measure whether the remaining micro-fit errors are still reducible under exact continued C7 optimization; this is diagnostic, not a generalization claim.'
    parent_model_sha256=(Digest "$parent/step001000.json")
    parent_adam_sha256=(Digest "$parent/step001000.json.adam.json")
    binary_sha256=(Digest $binary)
    scorer_sha256=(Digest $scorer)
    train_sha256=(Digest $train)
    dev_sha256=(Digest $dev)
    aux_sha256=(Digest $aux)
    persona_sha256=(Digest $persona)
    resume_from_step=1000
    additional_steps=500
    target_step=1500
    batch=8
    workers=4
    seed=42
    lr=0.0003
    decision_loss_share=0.25
    final_answer_weight=1
    no_reinitialization=$true
    dev_or_aux_used_for_selection=$false
    full_course_started=$false
    sealed_test_opened=$false
    advancement_gate='None; report train fit and generalization separately, then decide the next stage.'
}) $contractPath
$checkpoint="$run/step001500.json"
$argsList=@('train-chat','-data',$train,'-persona',$persona,'-init',"$parent/step001000.json",'-tokenizer-from-init','-dim','64','-layers','3','-batch','8','-workers','4','-lr','0.0003','-seed','42','-steps','500','-log-every','100','-save-every','0','-loss-samples','96','-final-answer-weight','1','-decision-loss-share','0.25','-save-state','-out',$checkpoint,'-resume-state',"$parent/step001000.json.adam.json")
SaveJson @{utc=[DateTime]::UtcNow.ToString('o');target_step=1500;additional_steps=500;arguments=$argsList;exact_resume=$true;init_sha256=(Digest "$parent/step001000.json");resume_state_sha256=(Digest "$parent/step001000.json.adam.json");contract_sha256=(Digest $contractPath)} "$run/step001500.training.contract.json"
$env:GOMAXPROCS='8';$env:GOGC='200'
RunModel $argsList "$run/step001500.training.log"
$state=Get-Content -LiteralPath "$checkpoint.adam.json" -Raw | ConvertFrom-Json
$sp=$state.payload
if($state.version -ne 2 -or $sp.step -ne 1500 -or $sp.batch -ne 8 -or $sp.workers -ne 4 -or $sp.seed -ne 42 -or $sp.lr -ne .0003 -or $sp.decision_loss_share -ne .25 -or $sp.final_answer_weight -ne 1 -or $sp.checkpoint_sha256 -ne (Digest $checkpoint) -or $sp.dataset_sha256 -ne (Digest $train) -or $sp.persona_sha256 -ne (Digest $persona)) { throw 'The resumed 1500-step checkpoint or state failed verification.' }
SaveJson @{utc=[DateTime]::UtcNow.ToString('o');step=1500;model_sha256=(Digest $checkpoint);adam_sha256=(Digest "$checkpoint.adam.json");protocol='proof full-vocabulary argmax64';rows=@(96,24,192);dev_used_for_selection=$false;aux_used_for_selection=$false} "$run/evaluation.contract.json"
Evaluate $checkpoint $train "$run/step001500.train"
Evaluate $checkpoint $dev "$run/step001500.dev"
Evaluate $checkpoint $aux "$run/step001500.shared"
$trainScore=Get-Content -LiteralPath "$run/step001500.train.paired.json" -Raw | ConvertFrom-Json
$devScore=Get-Content -LiteralPath "$run/step001500.dev.paired.json" -Raw | ConvertFrom-Json
$auxScore=Get-Content -LiteralPath "$run/step001500.shared.paired.json" -Raw | ConvertFrom-Json
SaveJson @{utc=[DateTime]::UtcNow.ToString('o');status='complete';fixed_final_step=1500;fixed_final_checkpoint=$checkpoint;train=$trainScore;dev=$devScore;shared_auxiliary=$auxScore;dev_used_for_selection=$false;aux_used_for_selection=$false;general_reasoning_proven=$false;full_course_started=$false;sealed_test_opened=$false} "$run/summary.json"
Write-Output "Micro extension finished. Train full-chain: $($trainScore.all_fields_and_answer -join '/'). No full course or deployment started."


