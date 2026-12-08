param()
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
Set-Location -LiteralPath $projectRoot
function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function SaveJson($Value,[string]$Path) {
    if(Test-Path -LiteralPath $Path) { throw "Preserve existing artifact: $Path" }
    $Value | ConvertTo-Json -Depth 18 | Set-Content -LiteralPath $Path -Encoding utf8
}
function RunModel([string[]]$Arguments,[string]$Log) {
    $jobs=@(Get-CimInstance Win32_Process | Where-Object { $_.Name -in @('tinygpt-v3-loss.exe','tinygpt-gelu.exe','tinygpt.test.exe') })
    if($jobs.Count -ge 2) { throw 'Both research model slots are occupied.' }
    & $binary @Arguments > $Log 2>&1
    if($LASTEXITCODE -ne 0) { throw "Model call failed; preserve and inspect $Log" }
}
function Evaluate([string]$Checkpoint,[string]$Cases,[string]$Prefix) {
    RunModel @('eval-reasoning','-model',$Checkpoint,'-cases',$Cases,'-training',$train,'-persona',$persona,'-answer-format','direct','-tokens','32','-out',"$Prefix.raw.json") "$Prefix.eval.log"
    & python -B -X utf8 $scorer --manifest "$package/manifest.json" --cases $Cases --training $train --report "$Prefix.raw.json" --out "$Prefix.paired.json" > "$Prefix.score.log" 2>&1
    if($LASTEXITCODE -ne 0) { throw "Strict score failed; preserve and inspect $Prefix.score.log" }
}

$run='out/reasoning-expansion/information-or-rebalance-v1'
if(Test-Path -LiteralPath $run) { throw 'Preserve existing output; choose a fresh run id.' }
$binary='out/tinygpt-v3-loss.exe'
$package='data/reasoning-information-or-rebalance/v1'
$train="$package/train.direct.jsonl"
$dev="$package/dev.direct.jsonl"
$uniqueTrain='data/reasoning-information-or-focus/v1/information/train.direct.jsonl'
$sourceDev='data/reasoning-information-or-focus/v1/information/dev.direct.jsonl'
$persona='data/reasoning-information-or-focus/v1/persona.json'
$init='out/reasoning-expansion/information-head-newton-v1/ridge001/model.json'
$baseline='out/reasoning-expansion/information-body-batch16-v1/step001000.json'
$scorer='scripts/score_information_or_rebalance.py'
$expected=@{
    $binary='c7a13719102ad0cfffd3ee281bbe47bb78b23b5c69d0543cc16050d6fd578cd5'
    "$package/manifest.json"='5fd160ec94548441e86a51c4f27507d8077378883e342d758283e6e4cccb4432'
    $train='8569dadbe5b85b979f7b4327dce5f81f112bcc5d585371841b23df1eb9a27add'
    $dev='03bd778bbdf8ccc833fc3d3be67da8c317c8c060033ad1d34c7b16e8dccb98c4'
    $uniqueTrain='056afc1a6895e46481b69801cbbc999fc6463c091878b7267f15fd2a34ff3ecc'
    $sourceDev='03bd778bbdf8ccc833fc3d3be67da8c317c8c060033ad1d34c7b16e8dccb98c4'
    $persona='8dae5731fdfb71e57ea32a5ef701246f368c3659c3a8d72059a247d678f20888'
    $init='ac996a0e2e791277b6f30bb6f46bc664add1f22db44feb1164d8784be1c3a6d2'
    $baseline='5cd213961b717dd7ed554f2629ae2114bd8045f54f16acc42faf7948c82144a4'
    'data/reasoning-information-or-focus/v1/manifest.json'='d09648022ad83f28f11331bb7e86fb6668bfbc555bd14e39e868a9229b19f61b'
    'out/reasoning-expansion/information-body-batch16-v1/contract.json'='89996cb9e8f18d882065c88aa56af973d56ef13101708968d30aa67b5048dc4e'
    'out/reasoning-expansion/information-body-batch16-v1/dev.paired.json'=''
}
foreach($path in $expected.Keys) {
    if(-not (Test-Path -LiteralPath $path)) { throw "Missing pinned artifact: $path" }
    if($expected[$path] -and (Digest $path) -ne $expected[$path]) { throw "Pinned artifact changed: $path" }
}
$generator='scripts/prepare_information_or_rebalance.py'
$manifest=Get-Content -LiteralPath "$package/manifest.json" -Raw | ConvertFrom-Json
if($manifest.generator_sha256 -ne (Digest $generator) -or $manifest.source_manifest_sha256 -ne (Digest 'data/reasoning-information-or-focus/v1/manifest.json') -or $manifest.files.'train.direct.jsonl'.sha256 -ne (Digest $train) -or $manifest.files.'dev.direct.jsonl'.sha256 -ne (Digest $dev) -or (Digest $scorer) -ne 'a31e301ec1aa84acefc92508991c72d8875eb1b4ab2385b16c28a29fe687e72c') { throw 'Boost data or scorer does not match the frozen contract.' }
if((Get-FileHash -LiteralPath $dev -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath $sourceDev -Algorithm SHA256).Hash) { throw 'Development file changed.' }
$baseContract=Get-Content -LiteralPath 'out/reasoning-expansion/information-body-batch16-v1/contract.json' -Raw | ConvertFrom-Json
$baseArgs=$baseContract.training_arguments -join ' '
if($baseContract.training_arguments[0] -ne 'train-chat' -or $baseArgs -notlike "* $init *" -or $baseArgs -notlike '*-batch 16*' -or $baseArgs -notlike '*-workers 4*' -or $baseArgs -notlike '*-lr 0.0001*' -or $baseArgs -notlike '*-seed 42*' -or $baseArgs -notlike '*-steps 1000*' -or $baseArgs -notlike '*-decision-loss-share 0.5*') { throw 'Matched baseline configuration changed.' }
$baselineScore=Get-Content -LiteralPath 'out/reasoning-expansion/information-body-batch16-v1/dev.paired.json' -Raw | ConvertFrom-Json
if($baselineScore.accuracy[0] -ne 619 -or $baselineScore.accuracy[1] -ne 640 -or $baselineScore.model_sha256 -ne (Digest $baseline)) { throw 'Expected matched baseline development report changed.' }

New-Item -ItemType Directory -Path $run | Out-Null
$contractPath="$run/contract.json"
SaveJson ([ordered]@{
    utc=[DateTime]::UtcNow.ToString('o')
    purpose='Test whether sampler reallocation improves OR-inside while retaining most OR-outside gains.'
    changed_factor='Only category sampling weights change: OR-outside categories receive 3 copies each (6/14=42.86%) and OR-inside categories 2 copies each (4/14=28.57%). Text, labels, split, model init, architecture, optimizer, step budget are matched.'
    binary_sha256=(Digest $binary)
    manifest_sha256=(Digest "$package/manifest.json")
    generator_sha256=(Digest $generator)
    scorer_sha256=(Digest $scorer)
    rebalanced_train_sha256=(Digest $train)
    unique_source_train_sha256=(Digest $uniqueTrain)
    dev_sha256=(Digest $sourceDev)
    persona_sha256=(Digest $persona)
    initialization_sha256=(Digest $init)
    baseline_model_sha256=(Digest $baseline)
    baseline_dev_accuracy=@(619,640)
    source_unique_train_rows=1792
    sampler_view_rows=3136
    source_dev_rows=640
    category_draw_share_or_outside='42.86% (baseline 25%)'
    category_draw_share_or_inside='28.57% (baseline 25%)'
    full_parameter_fresh_adam=$true
    steps=1000
    batch=16
    workers=4
    seed=42
    lr=0.0001
    decision_loss_share=0.5
    final_answer_weight=1
    eval='full-vocabulary greedy direct, 32 tokens'
    development_used_for_selection=$false
    auxiliary_used_for_selection=$false
    sealed_test_opened=$false
    deployment=$false
}) $contractPath
$checkpoint="$run/step001000.json"
$argsList=@('train-chat','-data',$train,'-persona',$persona,'-init',$init,'-tokenizer-from-init','-dim','64','-layers','3','-batch','16','-workers','4','-lr','0.0001','-seed','42','-steps','1000','-log-every','100','-save-every','0','-loss-samples','96','-final-answer-weight','1','-decision-loss-share','0.5','-save-state','-out',$checkpoint)
SaveJson @{utc=[DateTime]::UtcNow.ToString('o');target_step=1000;arguments=$argsList;fresh_adam=$true;init_sha256=(Digest $init);rebalanced_data_sha256=(Digest $train);contract_sha256=(Digest $contractPath)} "$run/step001000.training.contract.json"
$env:GOMAXPROCS='8';$env:GOGC='200'
RunModel $argsList "$run/step001000.training.log"
$state=Get-Content -LiteralPath "$checkpoint.adam.json" -Raw | ConvertFrom-Json
$sp=$state.payload
if($state.version -ne 2 -or $sp.step -ne 1000 -or $sp.batch -ne 16 -or $sp.workers -ne 4 -or $sp.seed -ne 42 -or $sp.lr -ne .0001 -or $sp.decision_loss_share -ne .5 -or $sp.final_answer_weight -ne 1 -or $sp.checkpoint_sha256 -ne (Digest $checkpoint) -or $sp.dataset_sha256 -ne (Digest $train) -or $sp.persona_sha256 -ne (Digest $persona)) { throw 'The 1000-step boosted checkpoint or optimizer state failed verification.' }
SaveJson @{utc=[DateTime]::UtcNow.ToString('o');step=1000;model_sha256=(Digest $checkpoint);adam_sha256=(Digest "$checkpoint.adam.json");unique_training_rows=1792;dev_rows=640;dev_used_for_selection=$false;sealed_test_opened=$false} "$run/evaluation.contract.json"
Evaluate $checkpoint $uniqueTrain "$run/step001000.source-train"
Evaluate $checkpoint $sourceDev "$run/step001000.dev"
$trainScore=Get-Content -LiteralPath "$run/step001000.source-train.paired.json" -Raw | ConvertFrom-Json
$devScore=Get-Content -LiteralPath "$run/step001000.dev.paired.json" -Raw | ConvertFrom-Json
SaveJson @{utc=[DateTime]::UtcNow.ToString('o');status='complete';fixed_final_step=1000;fixed_final_checkpoint=$checkpoint;source_train=$trainScore;dev=$devScore;baseline_dev_accuracy=@(619,640);development_used_for_selection=$false;sealed_test_opened=$false;general_information_reasoning_proven=$false;deployment=$false} "$run/summary.json"
Write-Output "OR inside/outside rebalancing finished. Dev=$($devScore.accuracy -join '/'), minimum group=$($devScore.minimum_semantic_cohort_accuracy). Not deployed."
