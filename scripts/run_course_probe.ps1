param(
    [string]$Python = "python",
    [string]$Init = "out/elementary-20m/run1-full.json",
    [string]$New = "data/units-elementary-1k-v1/train.jsonl",
    [string]$Replay = "data/multihop-six-replay/v1/replay.jsonl",
    [string]$Persona = "data/persona/rabbit.json",
    [string]$Tools = "tools",
    [string]$OutDir = "out/unit-course-probe-20261202",
    [int]$Steps = 55,
    [int]$Batch = 60,
    [double]$Lr = 0.0001,
    [int]$LogEvery = 10,
    [int]$SaveEvery = 10,
    [string]$Device = "cuda",
    [string]$Log = "unit-course-probe-20261202.log"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $PSCommandPath)
Set-Location $root

# U=1000, 36 new rows/update, P=2: 2*1000/36 = 55.5 -> 55 steps.
# Expected unique coverage = 1-(1-1/1000)^(55*36) = 86.2%; coverage-limited signal probe.
$expectedDraws = $Steps * 36
$expectedCoverage = 1 - [Math]::Pow(1 - 1.0 / 1000.0, $expectedDraws)

if ($Steps -ne 55 -or $Batch -ne 60) {
    Write-Warning "This template is frozen for the 1k/55-step probe; got steps=$Steps batch=$Batch"
}
if (-not (Test-Path $Init)) { throw "missing init: $Init" }
if (-not (Test-Path $New)) { throw "missing new: $New" }
if (-not (Test-Path $Replay)) { throw "missing replay: $Replay" }
if (Test-Path $OutDir) { throw "refusing to overwrite: $OutDir" }

Write-Host "coverage-limited signal probe: draws=$expectedDraws expected_unique=$([Math]::Round($expectedCoverage, 4))"

& $Python -u (Join-Path $Tools "..\scripts\train_binding_course.py") `
    --init $Init `
    --persona $Persona `
    --new $New `
    --replay $Replay `
    --out-dir $OutDir `
    --tools $Tools `
    --batch $Batch `
    --steps $Steps `
    --lr $Lr `
    --amp `
    --device $Device `
    --log-every $LogEvery `
    --save-every $SaveEvery `
    2>&1 | Tee-Object -FilePath $Log
