param(
    [ValidateSet('size','information')][string]$Task = 'size',
    [ValidateSet('direct','proof')][string]$Format = 'direct',
    [long]$Seed = 42,
    [ValidateRange(500,3000)][int]$MaxSteps = 1000,
    [ValidateRange(100,1000)][int]$EvalEvery = 500,
    [double]$LearningRate = 0.001,
    [string]$TrainingData = '',
    [string]$DevelopmentData = '',
    [string]$DataManifest = '',
    [string]$PersonaFile = 'data/persona/rabbit.json',
    [double]$DecisionLossShare = 0,
    [ValidateSet('','balanced-v1')][string]$TraceLossProfile = '',
    [string]$OutRoot = '',
    [string]$BinaryPath = 'out/tinygpt-trace-loss.exe',
    [string]$InitialCheckpoint = 'out/reasoning-4k.json'
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
function ProjectPath([string]$Path) {
    if ([IO.Path]::IsPathRooted($Path)) { return [IO.Path]::GetFullPath($Path) }
    return [IO.Path]::GetFullPath((Join-Path $projectRoot $Path))
}
function Digest([string]$Path) { return (Get-FileHash -Algorithm SHA256 -LiteralPath $Path).Hash.ToLowerInvariant() }
$binary = ProjectPath $BinaryPath
if (-not (Test-Path -LiteralPath $binary)) { throw "Build $BinaryPath before running this experiment." }
if ($LearningRate -le 0 -or [double]::IsNaN($LearningRate) -or [double]::IsInfinity($LearningRate)) { throw 'LearningRate must be finite and positive.' }
if($TrainingData -eq '' -or $DevelopmentData -eq '' -or $DataManifest -eq '' -or $OutRoot -eq ''){throw 'Explicit training/development/manifest/output paths required.'}
if([double]::IsNaN($DecisionLossShare) -or [double]::IsInfinity($DecisionLossShare) -or $DecisionLossShare -lt 0 -or $DecisionLossShare -ge 1){throw 'Decision loss share in [0,1).'}
if($TraceLossProfile -ne '' -and $DecisionLossShare -ne 0){throw 'Trace profile and decision share are mutually exclusive.'}
if($TraceLossProfile -ne '' -and ($Task -ne 'information' -or $Format -ne 'proof')){throw 'Trace profile runner requires information proof data.'}
$trainPath = ProjectPath $TrainingData
$devPath = ProjectPath $DevelopmentData
$personaPath = ProjectPath $PersonaFile
$initial = ProjectPath $InitialCheckpoint
$manifestPath = ProjectPath $DataManifest
foreach ($inputPath in @($trainPath,$devPath,$personaPath,$initial,$manifestPath)) {
    if (-not (Test-Path -LiteralPath $inputPath)) { throw "Missing experiment input: $inputPath" }
}
$manifest=Get-Content -LiteralPath $manifestPath -Raw -Encoding utf8 | ConvertFrom-Json
$manifestDirectory=[IO.Path]::GetDirectoryName($manifestPath)
if($trainPath -eq $devPath -or (Digest $trainPath) -eq (Digest $devPath)){throw 'Training and development inputs must differ.'}
foreach($role in @('train','dev')){
    $inputPath=if($role -eq 'train'){$trainPath}else{$devPath}
    $prefix=$manifestDirectory+[IO.Path]::DirectorySeparatorChar
    if(-not $inputPath.StartsWith($prefix,[StringComparison]::OrdinalIgnoreCase)){throw 'Stage inputs must belong to the manifest directory.'}
    $relative=$inputPath.Substring($prefix.Length).Replace('\','/')
    $entry=$manifest.files.PSObject.Properties[$relative]
    if($null -eq $entry -or $entry.Value.sha256 -ne (Digest $inputPath)){throw "Manifest does not bind stage input: $relative"}
    if(($null -ne $entry.Value.split -and $entry.Value.split -ne $role) -or ($null -ne $entry.Value.format -and $entry.Value.format -ne $Format)){throw "Manifest split/format mismatch: $relative"}
}
$trainingRows=@(Get-Content -LiteralPath $trainPath -Encoding utf8 | Where-Object {$_.Trim() -ne ''} | ForEach-Object {$_ | ConvertFrom-Json})
$developmentRows=@(Get-Content -LiteralPath $devPath -Encoding utf8 | Where-Object {$_.Trim() -ne ''} | ForEach-Object {$_ | ConvertFrom-Json})
if($trainingRows.Count -eq 0 -or $developmentRows.Count -eq 0 -or @($trainingRows+$developmentRows | Where-Object {$_.task -ne $Task}).Count -gt 0){throw 'Empty or mixed-task stage data.'}
foreach($role in @('train','dev')){
    $rows=if($role -eq 'train'){$trainingRows}else{$developmentRows}
    foreach($row in $rows){
        if($row.split -ne $role -or [string]::IsNullOrWhiteSpace([string]$row.answer) -or $row.answer -notin @('是','否','无法确定')){throw 'Row split or canonical gold mismatch.'}
        if([string]::IsNullOrWhiteSpace([string]$row.id) -or [string]::IsNullOrWhiteSpace([string]$row.group) -or [string]::IsNullOrWhiteSpace([string]$row.question)){throw 'Row id/group/question required.'}
        if($null -ne $row.answer_format -and $row.answer_format -ne $Format){throw 'Row answer format mismatch.'}
        if($row.messages.Count -ne 2 -or $row.messages[0].role -ne 'user' -or $row.messages[1].role -ne 'assistant' -or $row.messages[0].content -ne $row.question){throw 'Expected one matching question/answer pair.'}
        $target=[string]$row.messages[1].content
        $valid=if($Format -eq 'direct'){$target -ceq ('答案：'+$row.answer+'。')}else{
            $target.StartsWith('推导：',[StringComparison]::Ordinal) -and $target.EndsWith(('；答案：'+$row.answer+'。'),[StringComparison]::Ordinal) -and $target.IndexOf('；答案：',[StringComparison]::Ordinal) -gt 3 -and [regex]::Matches($target,'答案：').Count -eq 1
        }
        if(-not $valid -or $target.Contains("`r") -or $target.Contains("`n")){throw 'Supervised target does not match format and canonical gold.'}
    }
}
$expectedLabels=@($trainingRows.answer | Sort-Object -Unique)
if($expectedLabels.Count -lt 2 -or @($expectedLabels | Where-Object {$_ -notin @('是','否','无法确定')}).Count -gt 0){throw 'Training answers must declare two or three canonical classes.'}
if(@($developmentRows.answer | Where-Object {$_ -notin $expectedLabels}).Count -gt 0){throw 'Development class missing from training inventory.'}
if(@($expectedLabels | Where-Object {$_ -notin @($developmentRows.answer)}).Count -gt 0){throw 'Development does not cover every declared training class.'}
foreach($key in @('id','group','question','fact_scene')){
    $seen=[Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
    foreach($row in $trainingRows){if(-not [string]::IsNullOrWhiteSpace([string]$row.$key)){[void]$seen.Add([string]$row.$key)}}
    foreach($row in $developmentRows){if(-not [string]::IsNullOrWhiteSpace([string]$row.$key) -and $seen.Contains([string]$row.$key)){throw "Training/development overlap: $key"}}
}
$trialDirectory = Join-Path (ProjectPath $OutRoot) "$Task-$Format-s$Seed"
if (Test-Path -LiteralPath $trialDirectory) { throw "Preserving existing experiment: $trialDirectory. Choose a new -OutRoot." }
[void][IO.Directory]::CreateDirectory($trialDirectory)
function StoreJson($Value,[string]$Path) { $Value | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $Path -Encoding utf8 }
function RunDemo([string[]]$Arguments,[string]$Log) {
    & $binary @Arguments 2>&1 | Tee-Object -FilePath $Log
    if ($LASTEXITCODE -ne 0) { throw "TinyGPT exited $LASTEXITCODE. See $Log" }
}
function CountProperty($Object,[string]$Name) {
    if ($null -eq $Object) { return 0 }
    $property = $Object.PSObject.Properties[$Name]
    if ($null -eq $property) { return 0 }
    return [int]$property.Value
}
function Score($Report) {
    $correct,$total = 0,0
    foreach ($property in $Report.scores.PSObject.Properties) {
        $correct += [int]$property.Value.correct
        $total += [int]$property.Value.total
    }
    $recall = [ordered]@{}
    foreach ($label in $expectedLabels) {
        $property = $Report.confusion.PSObject.Properties[$label]
        $row = if ($null -eq $property) { $null } else { $property.Value }
        $labelTotal = 0
        if ($null -ne $row) { foreach ($p in $row.PSObject.Properties) { $labelTotal += [int]$p.Value } }
        $recall[$label] = if ($labelTotal -eq 0) { 0.0 } else { (CountProperty $row $label) / [double]$labelTotal }
    }
    return [pscustomobject]@{ correct=$correct; total=$total; recall=$recall; minimum_recall=($recall.Values | Measure-Object -Minimum).Minimum }
}
function Test-FoundationGate($Selected,[int]$CompletedSteps) {
    return ($CompletedSteps -ge 1000 -and $null -ne $Selected -and $Selected.train.total -gt 0 -and
        $Selected.train.correct/[double]$Selected.train.total -ge 0.99 -and $Selected.dev.minimum_recall -ge 0.95)
}
function StoreSummary([string]$Status,[string]$FailureMessage) {
    $summary = [ordered]@{ configuration=$configuration; completed_steps=$completed; status=$Status;
        stop_reason=$(if($Status -eq 'completed'){$reason}else{$null}); selected=$best; snapshots=$snapshots;
        sealed_test_opened=$false; seconds=$timer.Elapsed.TotalSeconds; finished_utc=$(if($Status -ne 'running'){[DateTime]::UtcNow.ToString('o')}else{$null}) }
    if ($Status -eq 'failed') { $summary.error = $FailureMessage }
    StoreJson $summary (Join-Path $trialDirectory 'summary.json')
}

$configuration = $null
$lastCheckpoint = $initial
$completed = 0
$snapshots = @()
$best = $null
$stale = 0
$reason = 'budget'
$timer = [Diagnostics.Stopwatch]::StartNew()
$previousLocation = Get-Location
try {
    $configuration = [ordered]@{
        task=$Task; answer_format=$Format; seed=$Seed; seed_meaning='sampler seed; all arms share the same warm-start weights'
        training_rows=$trainingRows.Count;development_rows=$developmentRows.Count;expected_labels=$expectedLabels;decision_loss_share=$DecisionLossShare;trace_loss_profile=$TraceLossProfile
        max_steps=$MaxSteps; evaluation_interval=$EvalEvery; min_early_stop_step=1000
        init=$initial; init_sha256=(Digest $initial); data=$trainPath; data_sha256=(Digest $trainPath)
        dev=$devPath; dev_sha256=(Digest $devPath); data_manifest_sha256=(Digest $manifestPath)
        persona_sha256=(Digest $personaPath); executable_sha256=(Digest $binary)
        dim=64; layers=3; heads=4; context=4096; batch=8; workers=4; lr=$LearningRate; final_answer_weight=1
        selection='dev correct count; tie maximum minimum-class recall; tie earliest update'
        stop_rule='after 1000 completed updates: selected checkpoint training accuracy >=0.99 and every selected checkpoint dev class recall >=0.95; or three consecutive dev selections without improvement; or max_steps'
        sealed_test_opened=$false; started_utc=[DateTime]::UtcNow.ToString('o')
    }
    StoreJson $configuration (Join-Path $trialDirectory 'configuration.json')
    StoreSummary 'running'
    Set-Location -LiteralPath $projectRoot
    while ($completed -lt $MaxSteps) {
        $additional = [math]::Min($EvalEvery,$MaxSteps-$completed)
        $next = $completed+$additional
        $checkpoint = Join-Path $trialDirectory ('step{0:D6}.json' -f $next)
        $trainingArguments = @('train-chat','-data',$trainPath,'-persona',$personaPath,'-init',$lastCheckpoint,'-tokenizer-from-init',
            '-dim','64','-layers','3','-batch','8','-workers','4','-lr',$LearningRate.ToString([Globalization.CultureInfo]::InvariantCulture),
            '-seed',"$Seed",'-steps',"$additional",'-log-every','100','-save-every','0','-loss-samples','96','-final-answer-weight','1','-save-state','-out',$checkpoint)
        $trainingArguments += @('-decision-loss-share',$DecisionLossShare.ToString([Globalization.CultureInfo]::InvariantCulture))
        if ($TraceLossProfile -ne '') { $trainingArguments += @('-trace-loss-profile',$TraceLossProfile) }
        if ($completed -gt 0) { $trainingArguments += @('-resume-state',($lastCheckpoint+'.adam.json')) }
        RunDemo $trainingArguments (Join-Path $trialDirectory ('step{0:D6}.train.log' -f $next))
        $evaluation = @{}
        foreach ($split in @('train','dev')) {
            $casesPath = if ($split -eq 'train') { $trainPath } else { $devPath }
            $reportPath = Join-Path $trialDirectory ('step{0:D6}.{1}.json' -f $next,$split)
            $tokens = if ($Format -eq 'direct') { 32 } else { 64 }
            RunDemo @('eval-reasoning','-model',$checkpoint,'-cases',$casesPath,'-training',$trainPath,'-persona',$personaPath,
                '-answer-format',$Format,'-tokens',"$tokens",'-out',$reportPath) (Join-Path $trialDirectory ('step{0:D6}.{1}.log' -f $next,$split))
            $evaluation[$split] = Score (Get-Content -LiteralPath $reportPath -Raw -Encoding utf8 | ConvertFrom-Json)
        }
        $snapshot = [ordered]@{ step=$next; model=$checkpoint; model_sha256=(Digest $checkpoint); state=($checkpoint+'.adam.json'); state_sha256=(Digest ($checkpoint+'.adam.json'));
            train=$evaluation.train; dev=$evaluation.dev; elapsed_seconds=$timer.Elapsed.TotalSeconds; exact_resume=($completed -gt 0) }
        $snapshots += [pscustomobject]$snapshot
        $improved = $null -eq $best -or $snapshot.dev.correct -gt $best.dev.correct -or
            ($snapshot.dev.correct -eq $best.dev.correct -and $snapshot.dev.minimum_recall -gt $best.dev.minimum_recall)
        if ($improved) { $best = [pscustomobject]$snapshot; $stale=0 } else { $stale++ }
        $completed=$next; $lastCheckpoint=$checkpoint
        if (Test-FoundationGate $best $completed) { $reason='foundation_gate'; }
        elseif ($completed -ge 1000 -and $stale -ge 3) { $reason='dev_plateau'; }
        $finished = $reason -ne 'budget' -or $completed -ge $MaxSteps
        StoreSummary $(if($finished){'completed'}else{'running'})
        Write-Output ("diagnostic task={0} format={1} seed={2} step={3} train={4}/{5} dev={6}/{7} min_recall={8:N3} stale={9}" -f
            $Task,$Format,$Seed,$completed,$snapshot.train.correct,$snapshot.train.total,$snapshot.dev.correct,$snapshot.dev.total,$snapshot.dev.minimum_recall,$stale)
        if ($reason -ne 'budget') { break }
    }
} catch {
    StoreSummary 'failed' $_.Exception.Message
    throw
} finally {
    Set-Location -LiteralPath $previousLocation
}
Write-Output "Selected on dev only: $($best.model). Stop: $reason. No sealed test evaluated."
