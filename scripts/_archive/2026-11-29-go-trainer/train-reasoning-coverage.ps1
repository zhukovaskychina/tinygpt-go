param(
    [ValidateSet('size','information')][string]$Task = 'size',
    [ValidateSet('direct','proof')][string]$Format = 'direct',
    [long]$Seed = 42,
    [ValidateRange(500,3000)][int]$MaxSteps = 1000,
    [ValidateRange(100,1000)][int]$EvalEvery = 500,
    [double]$LearningRate = 0.001,
    [ValidateSet('small','wide')][string]$TrainVariant = 'wide',
    [string]$DataRoot = 'data/reasoning-expansion/v3',
    [string]$OutRoot = '',
    [string]$BinaryPath = 'out/tinygpt-exp.exe',
    [string]$InitialCheckpoint = 'out/reasoning-4k.json'
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
function ProjectPath([string]$Path) {
    if ([IO.Path]::IsPathRooted($Path)) { return [IO.Path]::GetFullPath($Path) }
    return [IO.Path]::GetFullPath((Join-Path $projectRoot $Path))
}
$binary = ProjectPath $BinaryPath
if (-not (Test-Path -LiteralPath $binary)) { throw 'Build out/tinygpt-exp.exe before running this experiment.' }
if ($LearningRate -le 0 -or [double]::IsNaN($LearningRate) -or [double]::IsInfinity($LearningRate)) { throw 'LearningRate must be finite and positive.' }
$trainSuffix=if($TrainVariant -eq 'small'){'-small'}else{''}
if($OutRoot -eq ''){$OutRoot="out/reasoning-expansion/v3-$TrainVariant"}
$trainPath = Join-Path (ProjectPath $DataRoot) "$Task-train$trainSuffix.$Format.jsonl"
$devPath = Join-Path (ProjectPath $DataRoot) "$Task-dev.$Format.jsonl"
$personaPath = ProjectPath 'data/persona/rabbit.json'
$initial = ProjectPath $InitialCheckpoint
$manifestPath = Join-Path (ProjectPath $DataRoot) 'manifest.json'
foreach ($inputPath in @($trainPath,$devPath,$personaPath,$initial,$manifestPath)) {
    if (-not (Test-Path -LiteralPath $inputPath)) { throw "Missing experiment input: $inputPath" }
}
$trialDirectory = Join-Path (ProjectPath $OutRoot) "$Task-$Format-s$Seed"
if (Test-Path -LiteralPath $trialDirectory) { throw "Preserving existing experiment: $trialDirectory. Choose a new -OutRoot." }
[void][IO.Directory]::CreateDirectory($trialDirectory)
function Digest([string]$Path) { return (Get-FileHash -Algorithm SHA256 -LiteralPath $Path).Hash.ToLowerInvariant() }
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
    foreach ($label in @('是','否','无法确定')) {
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
        train_variant=$TrainVariant;data_factor='8 versus 64 independent training cohorts; same basic grammar, fixed steps and architecture'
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
