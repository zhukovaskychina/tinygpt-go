$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
function Digest([string]$Path){(Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()}
$directory=Join-Path $projectRoot 'out/reasoning-expansion/original-public-regression-v1'
if(Test-Path -LiteralPath $directory){throw 'Preserve existing regression'}
$binary=Join-Path $projectRoot 'out/tinygpt-v3-loss.exe'
if((Digest $binary) -ne 'c7a13719102ad0cfffd3ee281bbe47bb78b23b5c69d0543cc16050d6fd578cd5'){throw 'Frozen binary changed'}
$jobs=@()
foreach($entry in @(@('size','direct',32,528),@('information','proof',64,816))){
    $task,$format,$cap,$expected=$entry
    $selectionPath=Join-Path $projectRoot "out/reasoning-expansion/v3-loss-half-continued/$task-$format-s42/summary.json"
    $selection=Get-Content -LiteralPath $selectionPath -Raw -Encoding utf8 | ConvertFrom-Json
    $baselinePath=Join-Path $projectRoot "out/reasoning-expansion/v2/sealed/$task-base.json"
    $baseline=Get-Content -LiteralPath $baselinePath -Raw -Encoding utf8 | ConvertFrom-Json
    if($selection.status -ne 'completed' -or $selection.configuration.answer_format -ne $format -or $baseline.answer_format -ne $format){throw 'Selection/format mismatch'}
    if((Digest $selection.selected.model) -ne $selection.selected.model_sha256){throw 'Selected model changed'}
    if($baseline.results.Count -ne $expected){throw 'Unexpected original denominator'}
    $jobs += [pscustomobject]@{task=$task;format=$format;tokens=$cap;expected_rows=$expected;
        selection=$selectionPath;selection_sha256=(Digest $selectionPath);step=$selection.selected.step;
        model=$selection.selected.model;model_sha256=$selection.selected.model_sha256;
        cases=$baseline.cases;cases_sha256=(Digest $baseline.cases);training=$selection.configuration.data;training_sha256=(Digest $selection.configuration.data);
        persona=$selection.configuration.persona;persona_sha256=(Digest $selection.configuration.persona);
        baseline=$baselinePath;baseline_sha256=(Digest $baselinePath);report=(Join-Path $directory "$task.json")}
}
[void][IO.Directory]::CreateDirectory($directory)
$record=[ordered]@{status='running';purpose='public regression on previously opened v2 questions; not new blind evidence';
    selection='fixed completed v3 selected models from their own development summaries, before these predictions';
    use_for_new_selection=$false;new_heldout_opened=$false;binary_sha256=(Digest $binary);started_utc=[DateTime]::UtcNow.ToString('o');jobs=$jobs}
function StoreRecord{$record | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath (Join-Path $directory 'evaluation.json') -Encoding utf8}
function CheckInputs($Job){
    foreach($field in @('selection','model','cases','training','persona','baseline')){
        if((Digest $Job.$field) -ne $Job.($field+'_sha256')){throw "Regression input changed: $field"}
    }
    if((Digest $binary) -ne $record.binary_sha256){throw 'Binary changed'}
}
StoreRecord
try{
    foreach($job in $jobs){
        CheckInputs $job
        & $binary eval-reasoning -model $job.model -cases $job.cases -training $job.training -persona $job.persona -tokens $job.tokens -answer-format $job.format -out $job.report 2>&1 | Tee-Object -FilePath ($job.report+'.log')
        if($LASTEXITCODE -ne 0){throw 'Evaluation failed'}
        $result=Get-Content -LiteralPath $job.report -Raw -Encoding utf8 | ConvertFrom-Json
        if($result.results.Count -ne $job.expected_rows){throw 'Incomplete regression'}
        CheckInputs $job
    }
    $record.status='completed';$record.finished_utc=[DateTime]::UtcNow.ToString('o');StoreRecord
}catch{
    $record.status='failed';$record.error=$_.Exception.Message;StoreRecord;throw
}
