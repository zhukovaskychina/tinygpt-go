#Requires -Version 7.0
param(
    [Parameter(Mandatory)][ValidateSet('size','information')][string]$Task,
    [switch]$ValidateOnly
)

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '../../..')).Path
$binary = Join-Path $projectRoot 'out/tinygpt-v3-loss.exe'
$dataRoot = Join-Path $projectRoot 'data/reasoning-expansion/v3'
$manifestPath = Join-Path $dataRoot 'manifest.json'
$personaPath = Join-Path $projectRoot 'data/persona/rabbit.json'
$format = if ($Task -eq 'size') { 'direct' } else { 'proof' }
$tokens = if ($format -eq 'direct') { '32' } else { '64' }
$arm = "$Task-$format-s42"
$outputRoot = Join-Path $projectRoot 'out/reasoning-expansion/v3-loss-half-continued'
$trial = Join-Path $outputRoot $arm
$source = Join-Path $projectRoot "out/reasoning-expansion/v3-loss-half/$arm"
$sourceSummaryPath = Join-Path $source 'summary.json'
$initialModel = Join-Path $source 'step001000.json'
$initialState = $initialModel + '.adam.json'
$trainPath = Join-Path $dataRoot "$Task-train.$format.jsonl"
$devPath = Join-Path $dataRoot "$Task-dev.$format.jsonl"
$labels = @('是','否','无法确定')
$firstStep = 1000
$maxStep = 3000
$chunk = 500

function ReadJson([string]$Path) {
    Get-Content -LiteralPath $Path -Raw -Encoding utf8 | ConvertFrom-Json
}
function Digest([string]$Path) {
    (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}
function RequireEqual($Actual,$Expected,[string]$Name) {
    if ($Actual -cne $Expected) { throw "Unexpected $Name. Expected '$Expected', observed '$Actual'." }
}
function StoreJson($Value,[string]$Path) {
    $Value | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $Path -Encoding utf8
}
function CheckState([string]$Path,[int]$Step,[string]$ModelHash) {
    $state = ReadJson $Path
    RequireEqual $state.version 2 'Adam state version'
    foreach ($item in ([ordered]@{
        step=$Step; checkpoint_sha256=$ModelHash; dataset_sha256=$configuration.data_sha256
        persona_sha256=$configuration.persona_sha256; seed=42; batch=8; workers=4
        lr=0.001; final_answer_weight=1; decision_loss_share=0.5
    }).GetEnumerator()) {
        RequireEqual $state.payload.($item.Key) $item.Value "Adam state $($item.Key)"
    }
}
function RunDemo([string[]]$Arguments,[string]$Log) {
    & $binary @Arguments 2>&1 | Tee-Object -FilePath $Log
    if ($LASTEXITCODE -ne 0) { throw "TinyGPT exited $LASTEXITCODE. See $Log" }
}
function CheckFitLog([string[]]$Lines,[int]$PreviousStep,[int]$NextStep,[string]$StatePath) {
    if ($Lines -cnotcontains "resumed_step=$PreviousStep additional_steps=$chunk target_step=$NextStep" -or
        $Lines -cnotcontains "training_state=$StatePath step=$NextStep") {
        throw "Core step evidence does not match the required $PreviousStep to $NextStep continuation."
    }
}
function Score($Report,[int]$Rows) {
    $correct = 0
    $total = 0
    foreach ($property in $Report.scores.PSObject.Properties) {
        $correct += [int]$property.Value.correct
        $total += [int]$property.Value.total
    }
    RequireEqual $total $Rows 'evaluator denominator'
    RequireEqual $Report.results.Count $Rows 'evaluator result count'
    RequireEqual @($Report.results | Where-Object correct).Count $correct 'evaluator correct count'
    $recall = [ordered]@{}
    foreach ($label in $labels) {
        $row = $Report.confusion.PSObject.Properties[$label].Value
        $rowTotal = ($row.PSObject.Properties.Value | Measure-Object -Sum).Sum
        RequireEqual $rowTotal ($Rows / $labels.Count) "gold denominator for $label"
        $recall[$label] = [int]$row.PSObject.Properties[$label].Value / [double]$rowTotal
    }
    [pscustomobject]@{ correct=$correct; total=$total; recall=$recall; minimum_recall=($recall.Values | Measure-Object -Minimum).Minimum }
}
function ReplacesBest($Candidate,$Best) {
    ($Candidate.dev.correct -gt $Best.dev.correct -or
        ($Candidate.dev.correct -eq $Best.dev.correct -and $Candidate.dev.minimum_recall -gt $Best.dev.minimum_recall))
}
function FoundationGate($Selected) {
    ($Selected.train.correct / [double]$Selected.train.total -ge 0.99 -and $Selected.dev.minimum_recall -ge 0.95)
}
function StoreSummary([string]$Status,[string]$Failure = '') {
    $summary = [ordered]@{
        configuration=$configuration; status=$Status; completed_steps=$completed; additional_steps=($completed-$firstStep)
        stop_reason=if ($Status -eq 'completed') { $reason }; error=if ($Status -eq 'failed') { $Failure }
        pilot_selected=$pilot.selected; pilot_snapshots=$pilot.snapshots; selected=$best; snapshots=$snapshots
        foundation_gate=(FoundationGate $best); sealed_test_opened=$false; seconds=$timer.Elapsed.TotalSeconds
        finished_utc=if ($Status -ne 'running') { [DateTime]::UtcNow.ToString('o') }
    }
    StoreJson $summary (Join-Path $trial 'summary.json')
}

if (Test-Path -LiteralPath $trial) { throw "Preserving existing trial: $trial" }
$binaryHash = Digest $binary
RequireEqual $binaryHash 'c7a13719102ad0cfffd3ee281bbe47bb78b23b5c69d0543cc16050d6fd578cd5' 'binary SHA-256'
$manifestHash = Digest $manifestPath
RequireEqual $manifestHash 'bf9ea3aa9f2531bdbb48938cd289de010ec0c896e5992d5215b9705c7f9f07fb' 'manifest SHA-256'
$manifest = ReadJson $manifestPath
$pilotSummaryHash = Digest $sourceSummaryPath
$requiredSummaryHash = if ($Task -eq 'size') {
    '578e8087379030fba8d0d91fe0b30d4882dd0a8b709e106373574ede0614fc5e'
} else {
    '340c82e9506b1a99cbde25ef4e1b3a8ed302a8b2d4a83b1847d980a85c129366'
}
RequireEqual $pilotSummaryHash $requiredSummaryHash 'pilot summary SHA-256'
$pilot = ReadJson $sourceSummaryPath
RequireEqual $pilot.status 'completed' 'pilot status'
RequireEqual $pilot.completed_steps $firstStep 'pilot completed steps'
RequireEqual $pilot.sealed_test_opened $false 'pilot sealed status'
RequireEqual ($pilot.snapshots.step -join ',') '500,1000' 'pilot checkpoint sequence'
$lastPilot = $pilot.snapshots[-1]
RequireEqual $lastPilot.model $initialModel 'last pilot model path'
RequireEqual $lastPilot.state $initialState 'last pilot Adam path'
$initialModelHash = Digest $initialModel
$initialStateHash = Digest $initialState
RequireEqual $initialModelHash $lastPilot.model_sha256 'last pilot model SHA-256'
RequireEqual $initialStateHash $lastPilot.state_sha256 'last pilot Adam SHA-256'
$configuration = [ordered]@{
    task=$Task; answer_format=$format; seed=42; decision_loss_share=0.5
    training_rows=768; development_rows=384; evaluation_interval=$chunk; resumed_step=$firstStep; max_global_step=$maxStep
    init=$initialModel; init_sha256=$initialModelHash; init_state=$initialState; init_state_sha256=$initialStateHash
    data=$trainPath; data_sha256=(Digest $trainPath); dev=$devPath; dev_sha256=(Digest $devPath)
    data_manifest_sha256=$manifestHash; persona=$personaPath; persona_sha256=(Digest $personaPath)
    executable=$binary; executable_sha256=$binaryHash; runner_sha256=(Digest $PSCommandPath)
    dim=64; layers=3; heads=4; context=4096; batch=8; workers=4; lr=0.001; final_answer_weight=1
    source_summary=$sourceSummaryPath; source_summary_sha256=$pilotSummaryHash; pilot_init_sha256=$pilot.configuration.init_sha256
    selection='dev correct count; tie maximum minimum-class recall; tie earliest global update, including the pilot snapshots'
    stop_rule='selected train accuracy >=0.99 and every selected dev class recall >=0.95; or global step 3000'
    eval_tokens=[int]$tokens; sealed_test_opened=$false; started_utc=[DateTime]::UtcNow.ToString('o')
}
foreach ($name in @('task','answer_format','seed','decision_loss_share','training_rows','development_rows','evaluation_interval',
        'data','data_sha256','dev','dev_sha256','data_manifest_sha256','persona_sha256','executable_sha256',
        'dim','layers','heads','context','batch','workers','lr','final_answer_weight')) {
    RequireEqual $configuration[$name] $pilot.configuration.$name "pilot option $name"
}
foreach ($splitSpec in @(@{ Path=$trainPath; Split='train'; Rows=768; Hash=$configuration.data_sha256 },
        @{ Path=$devPath; Split='dev'; Rows=384; Hash=$configuration.dev_sha256 })) {
    $entry = $manifest.files.PSObject.Properties[[IO.Path]::GetFileName($splitSpec.Path)].Value
    RequireEqual $entry.sha256 $splitSpec.Hash 'split SHA-256'
    RequireEqual $entry.rows $splitSpec.Rows 'split rows'
    RequireEqual $entry.split $splitSpec.Split 'split role'
    RequireEqual $entry.format $format 'split answer format'
}
CheckState $initialState $firstStep $initialModelHash
$best = $pilot.snapshots[0]
foreach ($candidate in $pilot.snapshots) {
    if (ReplacesBest $candidate $best) { $best = $candidate }
}
RequireEqual $best.step $pilot.selected.step 'pilot selected step'
if ($ValidateOnly) {
    Write-Output "Validated frozen inputs and exact pilot state for $arm at step $firstStep."
    return
}

[void][IO.Directory]::CreateDirectory($trial)
$completed = $firstStep
$lastModel = $initialModel
$lastState = $initialState
$snapshots = @()
$reason = 'budget'
$timer = [Diagnostics.Stopwatch]::StartNew()
$previousLocation = Get-Location
try {
    Set-Location -LiteralPath $projectRoot
    StoreJson $configuration (Join-Path $trial 'configuration.json')
    StoreSummary 'running'
    while ($completed -lt $maxStep) {
        $next = $completed + $chunk
        $stem = 'step{0:D6}' -f $next
        $checkpoint = Join-Path $trial "$stem.json"
        $statePath = $checkpoint + '.adam.json'
        $fitLog = Join-Path $trial "$stem.fit.log"
        RunDemo @('train-chat','-data',$trainPath,'-persona',$personaPath,'-init',$lastModel,'-tokenizer-from-init',
            '-dim','64','-layers','3','-batch','8','-workers','4','-lr','0.001','-seed','42','-steps',"$chunk",
            '-log-every','100','-save-every','0','-loss-samples','96','-final-answer-weight','1','-decision-loss-share','0.5',
            '-resume-state',$lastState,'-save-state','-out',$checkpoint) $fitLog
        CheckFitLog (Get-Content -LiteralPath $fitLog -Encoding utf8) $completed $next $statePath
        $checkpointHash = Digest $checkpoint
        $stateHash = Digest $statePath
        CheckState $statePath $next $checkpointHash
        $evaluation = @{}
        foreach ($split in @('train','dev')) {
            $cases = if ($split -eq 'train') { $trainPath } else { $devPath }
            $rows = if ($split -eq 'train') { 768 } else { 384 }
            $report = Join-Path $trial "$stem.$split.json"
            RunDemo @('eval-reasoning','-model',$checkpoint,'-cases',$cases,'-training',$trainPath,'-persona',$personaPath,
                '-answer-format',$format,'-tokens',$tokens,'-out',$report) (Join-Path $trial "$stem.eval-$split.log")
            $evaluation[$split] = Score (ReadJson $report) $rows
        }
        $snapshot = [pscustomobject]@{
            step=$next; resumed_step=$completed; target_step=$next; state_step=$next; exact_resume=$true
            model=$checkpoint; model_sha256=$checkpointHash; state=$statePath; state_sha256=$stateHash
            fit_log=$fitLog; previous_model=$lastModel; previous_state=$lastState
            train=$evaluation.train; dev=$evaluation.dev; elapsed_seconds=$timer.Elapsed.TotalSeconds
        }
        $snapshots += $snapshot
        if (ReplacesBest $snapshot $best) { $best = $snapshot }
        $completed = $next
        $lastModel = $checkpoint
        $lastState = $statePath
        if (FoundationGate $best) { $reason = 'foundation_gate' }
        $finished = $reason -ne 'budget' -or $completed -ge $maxStep
        StoreSummary $(if ($finished) { 'completed' } else { 'running' })
        Write-Output "continuation task=$Task step=$completed train=$($snapshot.train.correct)/$($snapshot.train.total) dev=$($snapshot.dev.correct)/$($snapshot.dev.total) selected=$($best.step)"
        if ($finished) { break }
    }
} catch {
    StoreSummary 'failed' $_.Exception.Message
    throw
} finally {
    Set-Location -LiteralPath $previousLocation
}
Write-Output "Selected on dev only: $($best.model). Stop: $reason. No sealed test evaluated."
