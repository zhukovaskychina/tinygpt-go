#Requires -Version 7.0
$ErrorActionPreference = 'Stop'
$runner = Join-Path $PSScriptRoot '../../../scripts/train-reasoning-diagnostics.ps1'
$sandbox = Join-Path ([IO.Path]::GetTempPath()) ('tinygpt-runner-test-' + [guid]::NewGuid().ToString('N'))
[void][IO.Directory]::CreateDirectory($sandbox)
$failures = 0

function Assert-Check($Condition, [string]$Message) {
    if (-not $Condition) { throw $Message }
}

function Test-Trial([string]$Name, [scriptblock]$Check) {
    try {
        & $Check
        Write-Output "PASS $Name"
    } catch {
        $script:failures++
        Write-Output "FAIL ${Name}: $($_.Exception.Message)"
    }
}

function Invoke-Trial([long]$Seed) {
    $trial = Join-Path $sandbox "size-direct-s$Seed"
    $invokeError = $null
    try {
        & $runner -Seed $Seed -MaxSteps 1500 -EvalEvery 500 -DataRoot $sandbox -OutRoot $sandbox -BinaryPath $fixture -InitialCheckpoint $initial | Out-Null
    } catch {
        $invokeError = $_.Exception.Message
    }
    $summaryPath = Join-Path $trial 'summary.json'
    $initialStatusPath = Join-Path $trial 'observed-start.txt'
    [pscustomobject]@{
        error = $invokeError
        summary = if (Test-Path -LiteralPath $summaryPath) { Get-Content -LiteralPath $summaryPath -Raw | ConvertFrom-Json }
        initial_status = if (Test-Path -LiteralPath $initialStatusPath) { Get-Content -LiteralPath $initialStatusPath -Raw }
    }
}

try {
    $initial = Join-Path $sandbox 'fixture-initial.json'
    $fixture = Join-Path $sandbox 'fake-tinygpt.ps1'
    foreach ($name in @('fixture-initial.json','size-train.direct.jsonl','size-dev.direct.jsonl','manifest.json')) {
        Set-Content -LiteralPath (Join-Path $sandbox $name) -Value '{}' -Encoding utf8
    }
    @'
$ErrorActionPreference = 'Stop'
$parameters = @{}
for ($offset = 1; $offset -lt $args.Count; $offset++) {
    if ($offset + 1 -lt $args.Count -and -not $args[$offset + 1].StartsWith('-')) {
        $parameters[$args[$offset]] = $args[$offset + 1]
        $offset++
    }
}
$path = $parameters['-out']
$directory = Split-Path -Parent $path
$seed = [int]((Split-Path -Leaf $directory) -replace '^size-direct-s','')
$step = [int]((Split-Path -Leaf $path) -replace '^step(\d+)\..*$','$1')
if ($args[0] -eq 'train-chat') {
    if ($step -eq 500) {
        $summaryPath = Join-Path $directory 'summary.json'
        $status = 'missing'
        if (Test-Path -LiteralPath $summaryPath) {
            $summary = Get-Content -LiteralPath $summaryPath -Raw | ConvertFrom-Json
            $status = "$($summary.status)/$($summary.completed_steps)/$(@($summary.snapshots).Count)"
        }
        [IO.File]::WriteAllText((Join-Path $directory 'observed-start.txt'), $status)
        if ($seed -in @(44,46)) { exit 41 }
    }
    [IO.File]::WriteAllText($path, '{}')
    [IO.File]::WriteAllText($path + '.adam.json', '{}')
    exit 0
}
if ($args[0] -ne 'eval-reasoning') { exit 99 }
$isDev = $path.EndsWith('.dev.json')
if ($seed -eq 45 -and $step -eq 1000 -and $isDev) { exit 42 }
$hits = if (-not $isDev) { @(32,32,32) }
    elseif ($step -eq 500 -and $seed -eq 42) { @(30,32,32) }
    elseif ($step -le 1000) { @(31,31,31) }
    else { @(30,30,30) }
$labels = @('是','否','无法确定')
$confusion = [ordered]@{}
$correct = 0
for ($index = 0; $index -lt $labels.Count; $index++) {
    $label = $labels[$index]
    $confusion[$label] = @{ $label = $hits[$index]; invalid = 32 - $hits[$index] }
    $correct += $hits[$index]
}
@{ scores = @{ fixture = @{ correct = $correct; total = 96 } }; confusion = $confusion } |
    ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $path -Encoding utf8
exit 0
'@ | Set-Content -LiteralPath $fixture -Encoding utf8BOM

    Test-Trial 'gate requires minimum budget and qualified selected training and dev scores' {
        $runnerAst = [System.Management.Automation.Language.Parser]::ParseFile($runner, [ref]$null, [ref]$null)
        $gateFunction = $runnerAst.Find({
            param($node)
            $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Test-FoundationGate'
        }, $true)
        . ([scriptblock]::Create($gateFunction.Extent.Text))
        $qualified = @{ train = @{ correct = 96; total = 96 }; dev = @{ minimum_recall = 31/32 } }
        Assert-Check (-not (Test-FoundationGate $qualified 999)) 'Qualified selection must wait until the minimum budget.'
        Assert-Check (Test-FoundationGate $qualified 1000) 'Qualified selection must pass after the minimum budget.'
        $qualified.train.correct = 95
        Assert-Check (-not (Test-FoundationGate $qualified 1000)) '95/96 selected training correct is below 99%.'
    }
    Test-Trial 'current model cannot qualify a different selected checkpoint' {
        $result = Invoke-Trial 42
        Assert-Check ($null -eq $result.error) $result.error
        Assert-Check ($result.summary.selected.step -eq 500) '94/96 dev correct must keep the earlier model selected.'
        Assert-Check ($result.summary.selected.dev.minimum_recall -eq 0.9375) 'Expected selected dev recall below the threshold.'
        Assert-Check ($result.summary.snapshots[1].dev.minimum_recall -eq 0.96875) 'Expected the lower-ranked current model to clear the class threshold.'
        Assert-Check ($result.summary.stop_reason -eq 'budget' -and $result.summary.completed_steps -eq 1500) "Expected budget exhaustion, observed $($result.summary.stop_reason) at step $($result.summary.completed_steps)."
    }
    Test-Trial 'selected model can satisfy the gate after minimum completed updates' {
        $result = Invoke-Trial 43
        Assert-Check ($null -eq $result.error) $result.error
        Assert-Check ($result.summary.selected.step -eq 500) 'Exact dev score tie must retain the earlier model.'
        Assert-Check ($result.summary.stop_reason -eq 'foundation_gate' -and $result.summary.completed_steps -eq 1000) 'Expected the qualified selection to stop at step 1000.'
    }
    Test-Trial 'first chunk sees initial running summary' {
        $result = Invoke-Trial 44
        Assert-Check ($result.initial_status -eq 'running/0/0') "Expected running/0/0 before training, observed $($result.initial_status)."
    }
    Test-Trial 'first failed chunk writes a failed summary and propagates failure' {
        $result = Invoke-Trial 46
        Assert-Check ($result.error -match 'exited 41') 'The runner must propagate the native training failure.'
        Assert-Check ($null -ne $result.summary) 'First failure left no summary.'
        Assert-Check ($result.summary.status -eq 'failed' -and $result.summary.error -match 'exited 41') 'Expected first failure and the native exit status in the summary.'
        Assert-Check ($result.summary.completed_steps -eq 0 -and $null -eq $result.summary.selected -and @($result.summary.snapshots).Count -eq 0) 'First failure must retain empty progress.'
    }
    Test-Trial 'later evaluation failure preserves prior selection and propagates failure' {
        $result = Invoke-Trial 45
        Assert-Check ($result.error -match 'exited 42') 'The runner must propagate the native evaluation failure.'
        Assert-Check ($result.summary.status -eq 'failed' -and $result.summary.error -match 'exited 42') "Expected failed status, observed $($result.summary.status)."
        Assert-Check ($result.summary.completed_steps -eq 500 -and $result.summary.selected.step -eq 500 -and @($result.summary.snapshots).Count -eq 1) 'Expected prior completed snapshot and selection to be retained.'
    }
} finally {
    $resolvedSandbox = (Resolve-Path -LiteralPath $sandbox).Path
    if ($resolvedSandbox -eq $sandbox) { Remove-Item -LiteralPath $resolvedSandbox -Recurse -Force }
}

if ($failures -ne 0) { exit 1 }
