param()
$ErrorActionPreference='Stop'
$root=Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
Set-Location -LiteralPath $root
function Digest([string]$Path){(Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()}
function SaveJson($Value,[string]$Path){if(Test-Path -LiteralPath $Path){throw "Preserve existing artifact: $Path"};$Value|ConvertTo-Json -Depth 18|Set-Content -LiteralPath $Path -Encoding utf8}
function RunModel([string[]]$ModelArgs,[string]$Log){$jobs=@(Get-CimInstance Win32_Process|Where-Object{$_.Name -in @('tinygpt-v3-loss.exe','tinygpt-gelu.exe','tinygpt.test.exe')});if($jobs.Count -ge 2){throw 'Both research model slots are occupied.'};& $binary @ModelArgs > $Log 2>&1;if($LASTEXITCODE -ne 0){throw "Model call failed; preserve $Log"}}
function Evaluate([string]$Checkpoint,[string]$Prefix){
    RunModel @('eval-reasoning','-model',$Checkpoint,'-cases',$dev,'-training',$train,'-answer-format','proof','-tokens','64','-out',"$Prefix.raw.json") "$Prefix.eval.log"
    & python -B -X utf8 $scorer --manifest "$data/manifest.json" --cases $dev --training $train --report "$Prefix.raw.json" --out "$Prefix.score.json" > "$Prefix.score.log" 2>&1
    if($LASTEXITCODE -ne 0){throw "Strict scoring failed; preserve $Prefix.score.log"}
}
$data='data/numeric-size-joint/v4'
$train="$data/train.jsonl";$dev="$data/dev.jsonl"
$vocab='data/reasoning/vocabulary.txt';$init='out/reasoning-4k.json'
$binary='out/tinygpt-v3-loss.exe';$scorer='scripts/score_numeric_relation_weight1.py'
$out='out/reasoning-expansion/numeric-relation-weight1-v1'
if(Test-Path -LiteralPath $out){throw 'Preserve existing output; choose a fresh run ID.'}
$expected=@{
    $binary='c7a13719102ad0cfffd3ee281bbe47bb78b23b5c69d0543cc16050d6fd578cd5'
    $init='3f1f869504750bdf11b2601f4049ca21ae21dffbc2ac847b6367670715c157dc'
    "$data/manifest.json"='c31caa573a0600f63aac5cf98bc566f2aa159a37c5fa588492c0d48e4329f6ad'.Replace(' ','')
    $train='2a26b6714c56fc18a65fe1eee6a0f540cf41287b2ff3745c118e4b63ded49884'
    $dev='a61dad23a00f9743b16c8fd79b35ede3f4a95cad9ed41db9d2abf7bcd2cdbbc2'
    $vocab='8588536caeaae5260cab404d7afa1247d5ac08de01f908590646d767bb139e58'
    $scorer='ab2c12b50a997328616e3c1ef30c434b9af27162e065649b350cf94ba3b4c919'
}
foreach($path in $expected.Keys){if(-not(Test-Path -LiteralPath $path)){throw "Missing pinned input: $path"};if((Digest $path) -ne $expected[$path]){throw "Pinned input changed: $path"}}
$manifest=Get-Content -LiteralPath "$data/manifest.json" -Raw|ConvertFrom-Json
foreach($file in @('train.jsonl','dev.jsonl')){if($manifest.files.$file.sha256 -ne (Digest "$data/$file")){throw "Course manifest/file digest mismatch: $file"}}
New-Item -ItemType Directory -Path $out|Out-Null
$contract=[ordered]@{
    utc=[DateTime]::UtcNow.ToString('o');purpose='Joint size/information multi-depth training plus label-balanced numeric relation comparison; all values 0..20 appear in training while pair groups are disjoint.'
    binary_sha256=(Digest $binary);init_sha256=(Digest $init);manifest_sha256=(Digest "$data/manifest.json");generator_sha256=(Digest 'scripts/prepare_numeric_relation_balanced_v4.py')
    scorer_sha256=(Digest $scorer);train_sha256=(Digest $train);dev_sha256=(Digest $dev);vocabulary_sha256=(Digest $vocab)
    architecture='3 layers, 64 dim, 4 heads, 649 vocab, 4096 context';optimizer='fresh Adam, exact saved-state continuation after step 1000 (weight1 control)'
    total_steps=2000;checkpoints=@(1000,2000);batch=8;workers=4;seed=42;lr=0.0003;final_answer_weight=1;answer_format='neutral proof wrapper, max64 full-vocab greedy'
    selected_tasks=@('size','information','size numeric');excluded_task='position';holdout_read=$false;public_regression_used_for_selection=$false;deployment=$false
    predeclared_selection='maximize balanced_scope_macro_accuracy = mean(base eight task×difficulty cells) and mean(six numeric question categories); tie by numeric pair-group exact accuracy; exact tie selects earlier checkpoint'
}
SaveJson $contract "$out/contract.json"
$env:GOMAXPROCS='8';$env:GOGC='200'
$cp1000="$out/step001000.json"
$args1000=@('train-chat','-data',$train,'-vocab',$vocab,'-init',$init,'-dim','64','-layers','3','-batch','8','-workers','4','-lr','0.0003','-seed','42','-steps','1000','-log-every','100','-save-every','0','-loss-samples','96','-final-answer-weight','1','-save-state','-out',$cp1000)
SaveJson @{arguments=$args1000;target_step=1000;fresh_adam=$true;data_sha256=(Digest $train);init_sha256=(Digest $init);contract_sha256=(Digest "$out/contract.json")} "$out/step001000.training.contract.json"
RunModel $args1000 "$out/step001000.training.log"
$state=Get-Content -LiteralPath "$cp1000.adam.json" -Raw|ConvertFrom-Json;$p=$state.payload
if($state.version -ne 2 -or $p.step -ne 1000 -or $p.batch -ne 8 -or $p.workers -ne 4 -or $p.seed -ne 42 -or $p.lr -ne .0003 -or $p.final_answer_weight -ne 1 -or $p.checkpoint_sha256 -ne (Digest $cp1000) -or $p.dataset_sha256 -ne (Digest $train)){throw 'Step 1000 checkpoint/Adam state mismatch.'}
Evaluate $cp1000 "$out/step001000.dev"
$cp2000="$out/step002000.json"
$args2000=@('train-chat','-data',$train,'-init',$cp1000,'-tokenizer-from-init','-resume-state',"$cp1000.adam.json",'-dim','64','-layers','3','-batch','8','-workers','4','-lr','0.0003','-seed','42','-steps','1000','-log-every','100','-save-every','0','-loss-samples','96','-final-answer-weight','1','-save-state','-out',$cp2000)
SaveJson @{arguments=$args2000;target_step=2000;resume_state_sha256=(Digest "$cp1000.adam.json");data_sha256=(Digest $train);contract_sha256=(Digest "$out/contract.json")} "$out/step002000.training.contract.json"
RunModel $args2000 "$out/step002000.training.log"
$state=Get-Content -LiteralPath "$cp2000.adam.json" -Raw|ConvertFrom-Json;$p=$state.payload
if($state.version -ne 2 -or $p.step -ne 2000 -or $p.batch -ne 8 -or $p.workers -ne 4 -or $p.seed -ne 42 -or $p.lr -ne .0003 -or $p.final_answer_weight -ne 1 -or $p.checkpoint_sha256 -ne (Digest $cp2000) -or $p.dataset_sha256 -ne (Digest $train)){throw 'Step 2000 checkpoint/Adam state mismatch.'}
Evaluate $cp2000 "$out/step002000.dev"
$s1000=Get-Content -LiteralPath "$out/step001000.dev.score.json" -Raw|ConvertFrom-Json
$s2000=Get-Content -LiteralPath "$out/step002000.dev.score.json" -Raw|ConvertFrom-Json
$chosen=$cp1000;$step=1000;$pick=$s1000
if($s2000.balanced_scope_macro_accuracy -gt $s1000.balanced_scope_macro_accuracy -or ($s2000.balanced_scope_macro_accuracy -eq $s1000.balanced_scope_macro_accuracy -and ($s2000.numeric_pair_groups_all_correct[0]/$s2000.numeric_pair_groups_all_correct[1]) -gt ($s1000.numeric_pair_groups_all_correct[0]/$s1000.numeric_pair_groups_all_correct[1]))){$chosen=$cp2000;$step=2000;$pick=$s2000}
SaveJson @{utc=[DateTime]::UtcNow.ToString('o');selection_rule=$contract.predeclared_selection;chosen_step=$step;chosen_checkpoint=$chosen;chosen_sha256=(Digest $chosen);step1000_balanced_macro=$s1000.balanced_scope_macro_accuracy;step2000_balanced_macro=$s2000.balanced_scope_macro_accuracy;step1000_numeric_groups=$s1000.numeric_pair_groups_all_correct;step2000_numeric_groups=$s2000.numeric_pair_groups_all_correct;development_only=$true;holdout_read=$false;public_regression_used_for_selection=$false;deployment=$false} "$out/selection.json"
Write-Output "Joint numeric/size/information training finished. Chosen step=$step; dev balanced macro=$($pick.balanced_scope_macro_accuracy); numeric groups=$($pick.numeric_pair_groups_all_correct). Holdout unopened; not deployed."


