param()
$ErrorActionPreference='Stop'
$root=Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
Set-Location -LiteralPath $root
function Digest([string]$Path){(Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()}
function SaveJson($Value,[string]$Path){if(Test-Path -LiteralPath $Path){throw "Preserve existing artifact: $Path"};$Value|ConvertTo-Json -Depth 18|Set-Content -LiteralPath $Path -Encoding utf8}
function RunModel([string[]]$ModelArgs,[string]$Log){$jobs=@(Get-CimInstance Win32_Process|Where-Object{$_.Name -in @('tinygpt-v3-loss.exe','tinygpt-gelu.exe','tinygpt.test.exe')});if($jobs.Count -ge 2){throw 'Both research model slots are occupied.'};& $binary @ModelArgs > $Log 2>&1;if($LASTEXITCODE -ne 0){throw "Model call failed; preserve $Log"}}
function Evaluate([string]$Checkpoint,[string]$Prefix){
    RunModel @('eval-reasoning','-model',$Checkpoint,'-cases',$dev,'-training',$train,'-answer-format','proof','-tokens','64','-out',"$Prefix.raw.json") "$Prefix.eval.log"
    & python -B -X utf8 $scorer --manifest "$data/manifest.json" --cases $dev --training $train --report "$Prefix.raw.json" --out "$Prefix.paired.json" > "$Prefix.score.log" 2>&1
    if($LASTEXITCODE -ne 0){throw "Strict scoring failed; preserve $Prefix.score.log"}
}
$data='data/reasoning-size-information-multidepth/v1'
$train="$data/train.proof.jsonl";$dev="$data/dev.proof.jsonl"
$vocab='data/reasoning/vocabulary.txt';$init='out/reasoning-4k.json'
$binary='out/tinygpt-v3-loss.exe';$scorer='scripts/score_size_info_depth_course.py'
$out='out/reasoning-expansion/size-info-depth-course-v2'
if(Test-Path -LiteralPath $out){throw 'Preserve existing output; choose a fresh run ID.'}
$expected=@{
    $binary='c7a13719102ad0cfffd3ee281bbe47bb78b23b5c69d0543cc16050d6fd578cd5'
    $init='3f1f869504750bdf11b2601f4049ca21ae21dffbc2ac847b6367670715c157dc'
    "$data/manifest.json"='e98320982a15dc17b4e16c2a037abc7fe63f4894e2056c402253cd5d9d7f6106'
    $train='26d72e1f1d937709b5218dc98831a14ef767895d8a20d98b2178675404f2aa1a'
    $dev='b5d1a7fe600949183ac6ddbd550245e8b363648f0c0a7787c57a9926b868f639'
    $vocab='8588536caeaae5260cab404d7afa1247d5ac08de01f908590646d767bb139e58'
    $scorer='f456ce5e4b858d63800a3fad774ea262c6b363a0c8fadec24f20055bde68939f'
}
foreach($path in $expected.Keys){if(-not(Test-Path -LiteralPath $path)){throw "Missing pinned input: $path"};if($expected[$path] -and (Digest $path) -ne $expected[$path]){throw "Pinned input changed: $path"}}
$manifest=Get-Content -LiteralPath "$data/manifest.json" -Raw|ConvertFrom-Json
if($manifest.files.'train.proof.jsonl'.sha256 -ne (Digest $train) -or $manifest.files.'dev.proof.jsonl'.sha256 -ne (Digest $dev)){throw 'Course manifest/file digest mismatch.'}
New-Item -ItemType Directory -Path $out|Out-Null
$contract=[ordered]@{
    utc=[DateTime]::UtcNow.ToString('o');purpose='Fine-tune the existing shared reasoning checkpoint on only size and information tasks across the existing multi-depth course; position excluded.'
    binary_sha256=(Digest $binary);init_sha256=(Digest $init);manifest_sha256=(Digest "$data/manifest.json");generator_sha256=(Digest 'scripts/prepare_size_info_depth_course.py')
    scorer_sha256=(Digest $scorer);train_sha256=(Digest $train);dev_sha256=(Digest $dev);vocabulary_sha256=(Digest $vocab)
    architecture='3 layers, 64 dim, 4 heads, 649 vocab, 4096 context';optimizer='fresh Adam, exact saved-state continuation after step 500'
    steps=1000;batch=8;workers=4;seed=42;lr=0.0003;final_answer_weight=16;answer_format='neutral proof wrapper, max64 full-vocab greedy'
    selected_tasks=@('size','information');excluded_task='position';source_test_read=$false;public_regression_used_for_selection=$false;deployment=$false
}
SaveJson $contract "$out/contract.json"
$env:GOMAXPROCS='8';$env:GOGC='200'
$cp500="$out/step000500.json"
$args500=@('train-chat','-data',$train,'-vocab',$vocab,'-init',$init,'-dim','64','-layers','3','-batch','8','-workers','4','-lr','0.0003','-seed','42','-steps','500','-log-every','100','-save-every','0','-loss-samples','96','-final-answer-weight','16','-save-state','-out',$cp500)
SaveJson @{arguments=$args500;target_step=500;fresh_adam=$true;data_sha256=(Digest $train);init_sha256=(Digest $init);contract_sha256=(Digest "$out/contract.json")} "$out/step000500.training.contract.json"
RunModel $args500 "$out/step000500.training.log"
$state=Get-Content -LiteralPath "$cp500.adam.json" -Raw|ConvertFrom-Json;$p=$state.payload
if($state.version -ne 2 -or $p.step -ne 500 -or $p.batch -ne 8 -or $p.workers -ne 4 -or $p.seed -ne 42 -or $p.lr -ne .0003 -or $p.final_answer_weight -ne 16 -or $p.checkpoint_sha256 -ne (Digest $cp500) -or $p.dataset_sha256 -ne (Digest $train)){throw 'Step 500 checkpoint/Adam state mismatch.'}
Evaluate $cp500 "$out/step000500.dev"
$cp1000="$out/step001000.json"
$args1000=@('train-chat','-data',$train,'-vocab',$vocab,'-init',$cp500,'-tokenizer-from-init','-resume-state',"$cp500.adam.json",'-dim','64','-layers','3','-batch','8','-workers','4','-lr','0.0003','-seed','42','-steps','500','-log-every','100','-save-every','0','-loss-samples','96','-final-answer-weight','16','-save-state','-out',$cp1000)
SaveJson @{arguments=$args1000;target_step=1000;resume_state_sha256=(Digest "$cp500.adam.json");data_sha256=(Digest $train);contract_sha256=(Digest "$out/contract.json")} "$out/step001000.training.contract.json"
RunModel $args1000 "$out/step001000.training.log"
$state=Get-Content -LiteralPath "$cp1000.adam.json" -Raw|ConvertFrom-Json;$p=$state.payload
if($state.version -ne 2 -or $p.step -ne 1000 -or $p.batch -ne 8 -or $p.workers -ne 4 -or $p.seed -ne 42 -or $p.lr -ne .0003 -or $p.final_answer_weight -ne 16 -or $p.checkpoint_sha256 -ne (Digest $cp1000) -or $p.dataset_sha256 -ne (Digest $train)){throw 'Step 1000 checkpoint/Adam state mismatch.'}
Evaluate $cp1000 "$out/step001000.dev"
$s500=Get-Content -LiteralPath "$out/step000500.dev.paired.json" -Raw|ConvertFrom-Json
$s1000=Get-Content -LiteralPath "$out/step001000.dev.paired.json" -Raw|ConvertFrom-Json
$pick=$s500;$chosen=$cp500;$chosenStep=500
if($s1000.difficulty_cell_macro_accuracy -gt $s500.difficulty_cell_macro_accuracy -or ($s1000.difficulty_cell_macro_accuracy -eq $s500.difficulty_cell_macro_accuracy -and ($s1000.by_task.size.minimum_class_recall+$s1000.by_task.information.minimum_class_recall) -gt ($s500.by_task.size.minimum_class_recall+$s500.by_task.information.minimum_class_recall))){$pick=$s1000;$chosen=$cp1000;$chosenStep=1000}
SaveJson @{utc=[DateTime]::UtcNow.ToString('o');selection_rule='maximize mean accuracy over eight task×difficulty cells; tie by sum of the two task minimum class recalls; exact tie selects earlier step';chosen_step=$chosenStep;chosen_checkpoint=$chosen;chosen_sha256=(Digest $chosen);step500_macro=$s500.difficulty_cell_macro_accuracy;step1000_macro=$s1000.difficulty_cell_macro_accuracy;development_only=$true;source_test_read=$false;public_regression_used_for_selection=$false;deployment=$false} "$out/selection.json"
Write-Output "Multi-depth size/information fine-tune finished. Chosen step=$chosenStep; dev task×difficulty macro=$($pick.difficulty_cell_macro_accuracy). No source test was read; not deployed."
