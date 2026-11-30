param(
    [string]$Model = 'out/l0-copy-expand/l0-copy-expand.json',
    [string]$OutRoot = '',
    [int]$TrainLimit = 500,
    [int]$Limit = 0,
    [string]$Task = '',
    [string]$Split = '',
    [string]$Go = 'go',
    [string]$Python = 'python',
    [string]$Persona = 'data/persona/rabbit.json'
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root

$data = 'data/l0-copy-expand/v1'
$manifest = Join-Path $data 'manifest.json'
$expectedManifest = 'c8e6dfca26c00595b3d3ce4e44e7f73be6eb5f807b00218687305cec096784ab'
if (-not (Test-Path -LiteralPath $Model)) { throw "missing model: $Model" }
if (-not (Test-Path -LiteralPath $manifest)) { throw "missing manifest: $manifest" }
$manifestSha = (Get-FileHash -LiteralPath $manifest -Algorithm SHA256).Hash.ToLowerInvariant()
if ($manifestSha -ne $expectedManifest) { throw "L0 copy-expand manifest SHA mismatch: $manifestSha" }

if (-not $OutRoot) {
    $OutRoot = Join-Path 'out/l0-copy-expand-eval' (Get-Date -Format 'yyyyMMdd-HHmmss')
}
if (Test-Path -LiteralPath $OutRoot) { throw "refusing to overwrite existing output: $OutRoot" }
New-Item -ItemType Directory -Path $OutRoot -Force | Out-Null

$allTasks = @('t00', 't01', 't02', 't04v')
$allSplits = @('train', 'dev-same', 'dev-seen', 'dev-unseen')
if ($Task -and $Task -notin $allTasks) { throw "unknown task: $Task" }
if ($Split -and $Split -notin $allSplits) { throw "unknown split: $Split" }
$tasks = if ($Task) { @($Task) } else { $allTasks }
$splits = if ($Split) { @($Split) } else { $allSplits }

foreach ($t in $tasks) {
    foreach ($s in $splits) {
        $cases = Join-Path $data "$t-$s.jsonl"
        $training = Join-Path $data "$t-train.jsonl"
        $report = Join-Path $OutRoot "$t-$s.json"
        $log = Join-Path $OutRoot "$t-$s.log"
        $runLimit = 0
        if ($Limit -gt 0) {
            $runLimit = $Limit
        } elseif ($s -eq 'train' -and $TrainLimit -gt 0) {
            $runLimit = $TrainLimit
        }
        Write-Host "=== $t/$s limit=$runLimit model=$Model"
        & $Go run . eval-reasoning `
            -model $Model `
            -cases $cases `
            -training $training `
            -out $report `
            -answer-format direct `
            -tokens 16 `
            -persona $Persona `
            -limit $runLimit 2>&1 | Tee-Object -FilePath $log
        if ($LASTEXITCODE -ne 0) { throw "eval failed: $t/$s; see $log" }
    }
}

& $Python -I scripts/summarize_l0_copy_expand.py --reports $OutRoot --train-limit $TrainLimit
if ($LASTEXITCODE -ne 0) { throw "summary failed: $OutRoot" }
Write-Host "reports=$OutRoot"
