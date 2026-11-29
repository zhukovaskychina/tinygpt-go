param([string]$Root='out/reasoning-expansion/v2',[string]$BinaryPath='out/tinygpt-exp.exe')
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
function ResolveProject([string]$Path) {
    if([IO.Path]::IsPathRooted($Path)){return [IO.Path]::GetFullPath($Path)}
    return [IO.Path]::GetFullPath((Join-Path $projectRoot $Path))
}
function Digest([string]$Path){(Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()}
function ReadJson([string]$Path){Get-Content -LiteralPath $Path -Raw -Encoding utf8 | ConvertFrom-Json}
$Root=ResolveProject $Root
$binary=ResolveProject $BinaryPath
$selectionPath=Join-Path $Root 'selection.json'
$selection=ReadJson $selectionPath
if($selection.sealed_predictions_read){throw 'This runner requires the original pre-test selection.'}
$dataRoot=Join-Path $projectRoot 'data/reasoning-expansion/v2'
$manifestPath=Join-Path $dataRoot 'manifest.json'
if((Digest $manifestPath) -ne $selection.data_manifest_sha256){throw 'Frozen manifest changed.'}
$manifest=ReadJson $manifestPath
$jobs=@()
foreach($task in @('size','information')) {
    $winner=$selection.selected.$task.candidate
    if($null -eq $winner -or $winner.task -ne $task){throw "Missing selected task: $task"}
    if((Digest $winner.model) -ne $winner.model_sha256 -or (Digest $winner.state) -ne $winner.state_sha256){throw 'Selected checkpoint/state changed.'}
    if((Digest $binary) -ne $winner.executable_sha256){throw 'Use the exact training/evaluation binary.'}
    if((Digest $winner.training_data) -ne $winner.training_sha256){throw 'Training input changed.'}
    if((Digest $winner.persona) -ne $winner.persona_sha256){throw 'Persona input changed.'}
    foreach($variant in @('base','reordered','no-noise','renamed')) {
        $suffix=if($variant -eq 'base'){''}else{"-$variant"}
        $name="$task-test$suffix.$($winner.format).jsonl"
        $entry=$manifest.files.PSObject.Properties[$name]
        if($null -eq $entry){throw "Missing manifest file: $name"}
        $cases=Join-Path $dataRoot $name
        if((Digest $cases) -ne $entry.Value.sha256){throw "Frozen cases changed: $name"}
        $jobs += [pscustomobject]@{task=$task;variant=$variant;winner=$winner;cases=$cases;cases_sha256=$entry.Value.sha256;expected_rows=$entry.Value.rows}
    }
}
$output=Join-Path $Root 'sealed'
if(Test-Path -LiteralPath $output){throw "Preserving existing sealed results: $output"}
[void][IO.Directory]::CreateDirectory($output)
Copy-Item -LiteralPath $selectionPath -Destination (Join-Path $output 'selection-before-test.json')
$record=[ordered]@{status='running';started_utc=[DateTime]::UtcNow.ToString('o');selection_sha256=(Digest $selectionPath);manifest_sha256=(Digest $manifestPath);binary_sha256=(Digest $binary);no_further_tuning_on_this_test=$true;jobs=@()}
function StoreRecord {$record | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath (Join-Path $output 'evaluation.json') -Encoding utf8}
function AssertFrozenJob($Job) {
    if((Digest $selectionPath) -ne $record.selection_sha256 -or (Digest $manifestPath) -ne $record.manifest_sha256 -or
        (Digest $binary) -ne $record.binary_sha256 -or (Digest $Job.winner.training_data) -ne $Job.winner.training_sha256 -or
        (Digest $Job.cases) -ne $Job.cases_sha256 -or (Digest $Job.winner.model) -ne $Job.winner.model_sha256 -or
        (Digest $Job.winner.persona) -ne $Job.winner.persona_sha256){throw 'Inputs changed during evaluation.'}
}
StoreRecord
$previousLocation=Get-Location
try {
    Set-Location -LiteralPath $projectRoot
    foreach($job in $jobs) {
        AssertFrozenJob $job
        $report=Join-Path $output "$($job.task)-$($job.variant).json"
        $cap=if($job.winner.format -eq 'direct'){32}else{64}
        $arguments=@('eval-reasoning','-model',$job.winner.model,'-cases',$job.cases,'-training',$job.winner.training_data,
            '-persona',$job.winner.persona,'-tokens',"$cap",'-answer-format',$job.winner.format,'-out',$report)
        & $binary @arguments 2>&1 | Tee-Object -FilePath ($report+'.log')
        if($LASTEXITCODE -ne 0){throw "Evaluation failed: $($job.task)/$($job.variant)"}
        $result=ReadJson $report
        if($result.results.Count -ne $job.expected_rows){throw 'Evaluation omitted cases.'}
        AssertFrozenJob $job
        $record.jobs += [pscustomobject]@{task=$job.task;variant=$job.variant;report=$report;sha256=(Digest $report);cases_sha256=$job.cases_sha256;rows=$result.results.Count}
        StoreRecord
    }
    $record.status='completed'
    $record.finished_utc=[DateTime]::UtcNow.ToString('o')
    StoreRecord
} catch {
    $record.status='failed'
    $record.error=$_.Exception.Message
    StoreRecord
    throw
} finally {Set-Location -LiteralPath $previousLocation}
