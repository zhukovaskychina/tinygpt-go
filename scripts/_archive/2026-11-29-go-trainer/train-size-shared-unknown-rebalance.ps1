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

$run='out/reasoning-expansion/size-shared-unknown-rebalance-v1'
if(Test-Path -LiteralPath $run) { throw 'Preserve existing output; choose a fresh run id.' }
$binary='out/tinygpt-v3-loss.exe'
$source='data/reasoning-size-pair-rebalance/v1'
$train="$source/size/train.proof.jsonl"
$dev="$source/size/dev.proof.jsonl"
$aux="$source/size/dev-shared.proof.jsonl"
$persona="$source/persona.json"
$scorer='scripts/score_size_shared_unknown_rebalance.py'
$init='out/reasoning-expansion/size-pair-fields-micro-extension-v1/step001500.json'
$expected=@{
    $binary='c7a13719102ad0cfffd3ee281bbe47bb78b23b5c69d0543cc16050d6fd578cd5'
    "$source/manifest.json"='eda3ac03f4fdea08fabb0dd3477494ae8703839f556dc729ddb87269a51296a3'
    $train='55b954b154f2ecb19cde905bee5045ef2d671166c4c6e73609c40b13feec1318'
    $dev='24e30b6ff0b44fcb88408acbfa20eb329fdd9ba32be953bc0e8dc4ae34cd6044'
    $aux='c33facf57d9f131a3973d1f758af7b33e76f7ba541987c02a877b87a3d42ea1c'
    $persona='8dae5731fdfb71e57ea32a5ef701246f368c3659c3a8d72059a247d678f20888'
    $scorer='d41821b484f9043ad20f35a0578b7e8ef8dbd681ed642a3c6d51fdc59eeddd25'
    $init=''
}
foreach($path in $expected.Keys) {
    if(-not (Test-Path -LiteralPath $path)) { throw "Missing pinned artifact: $path" }
    if($expected[$path] -and (Digest $path) -ne $expected[$path]) { throw "Pinned artifact changed: $path" }
}
$micro=Get-Content -LiteralPath 'out/reasoning-expansion/size-pair-fields-micro-extension-v1/step001500.train.paired.json' -Raw | ConvertFrom-Json
if($micro.all_fields_and_answer[0] -ne 96 -or $micro.all_fields_and_answer[1] -ne 96 -or $micro.model_sha256 -ne (Digest $init)) { throw 'The registered micro-fit prerequisite is not satisfied.' }
New-Item -ItemType Directory -Path $run | Out-Null
$contractPath="$run/contract.json"
SaveJson ([ordered]@{
    utc=[DateTime]::UtcNow.ToString('o')
    purpose='Reallocate sampler probability toward shared-endpoint unknown cases; isolate the effect while preserving all prompts, labels, IDs, and eval views.'
    binary_sha256=(Digest $binary)
    init_sha256=(Digest $init)
    micro_prerequisite_sha256=(Digest 'out/reasoning-expansion/size-pair-fields-micro-extension-v1/step001500.train.paired.json')
    scorer_sha256=(Digest $scorer)
    manifest_sha256=(Digest "$source/manifest.json")
    train_sha256=(Digest $train)
    dev_sha256=(Digest $dev)
    aux_sha256=(Digest $aux)
    persona_sha256=(Digest $persona)
    train_rows=1600
    dev_rows=24
    auxiliary_rows=192
    init_has_prior_micro_field_fit=$true
    optimizer='fresh Adam; do not reuse micro Adam state'
    steps=1000
    batch=8
    workers=4
    seed=42
    lr=0.0003
    decision_loss_share=0.25
    final_answer_weight=1
    proof_format='free generation, full-vocabulary greedy argmax, max64 tokens'
    dev_used_for_selection=$false
    aux_used_for_selection=$false
    full_course_started=$true
    sealed_test_opened=$false
    deployment=$false
}) $contractPath
$checkpoint="$run/step001000.json"
$argsList=@('train-chat','-data',$train,'-persona',$persona,'-init',$init,'-tokenizer-from-init','-dim','64','-layers','3','-batch','8','-workers','4','-lr','0.0003','-seed','42','-steps','1000','-log-every','100','-save-every','0','-loss-samples','96','-final-answer-weight','1','-decision-loss-share','0.25','-save-state','-out',$checkpoint)
SaveJson @{utc=[DateTime]::UtcNow.ToString('o');target_step=1000;arguments=$argsList;fresh_adam=$true;init_sha256=(Digest $init);data_sha256=(Digest $train);contract_sha256=(Digest $contractPath)} "$run/step001000.training.contract.json"
$env:GOMAXPROCS='8';$env:GOGC='200'
RunModel $argsList "$run/step001000.training.log"
$state=Get-Content -LiteralPath "$checkpoint.adam.json" -Raw | ConvertFrom-Json
$sp=$state.payload
if($state.version -ne 2 -or $sp.step -ne 1000 -or $sp.batch -ne 8 -or $sp.workers -ne 4 -or $sp.seed -ne 42 -or $sp.lr -ne .0003 -or $sp.decision_loss_share -ne .25 -or $sp.final_answer_weight -ne 1 -or $sp.checkpoint_sha256 -ne (Digest $checkpoint) -or $sp.dataset_sha256 -ne (Digest $train) -or $sp.persona_sha256 -ne (Digest $persona)) { throw 'The 1000-step rebalance checkpoint or Adam state failed verification.' }
SaveJson @{utc=[DateTime]::UtcNow.ToString('o');step=1000;model_sha256=(Digest $checkpoint);adam_sha256=(Digest "$checkpoint.adam.json");protocol='proof full-vocabulary argmax64';rows=@(1600,24,192);dev_used_for_selection=$false;aux_used_for_selection=$false} "$run/evaluation.contract.json"
Evaluate $checkpoint $train "$run/step001000.train"
Evaluate $checkpoint $dev "$run/step001000.dev"
Evaluate $checkpoint $aux "$run/step001000.shared"
$trainScore=Get-Content -LiteralPath "$run/step001000.train.paired.json" -Raw | ConvertFrom-Json
$devScore=Get-Content -LiteralPath "$run/step001000.dev.paired.json" -Raw | ConvertFrom-Json
$auxScore=Get-Content -LiteralPath "$run/step001000.shared.paired.json" -Raw | ConvertFrom-Json
SaveJson @{utc=[DateTime]::UtcNow.ToString('o');status='complete';fixed_final_step=1000;fixed_final_checkpoint=$checkpoint;train=$trainScore;dev=$devScore;shared_auxiliary=$auxScore;dev_used_for_selection=$false;aux_used_for_selection=$false;general_reasoning_proven=$false;deployment=$false;sealed_test_opened=$false} "$run/summary.json"
Write-Output "Shared-unknown rebalanced size course finished. Dev final=$($devScore.accuracy -join '/'), dev full-chain=$($devScore.all_fields_and_answer -join '/'). Not deployed."
