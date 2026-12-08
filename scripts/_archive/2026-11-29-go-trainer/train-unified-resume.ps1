param(
    # 起点必须是 extend-vocab -target-vocab 产出的热启动检查点。随机初始化 + 4,161 词表
    # 实测会在 1,200 行上塌缩成只答"否"，因此这里强制要求 4,161 词的扩展检查点。
    [string]$Source = 'out/capability-plan-v1/warm-4161.json',
    [string]$Corpus = 'data/unified-corpus/v1/train.jsonl',
    [string]$Run = 'out/unified-resume-v1',
    [int]$Steps = 107738,          # 17,238 行 × 50 epoch ÷ batch 8
    [int]$MaxSteps = 215476,       # 上限 100 epoch，脚本拒绝超过
    [int]$Batch = 8,
    [int]$Workers = 4,
    [int]$SnapshotEvery = 20000,
    [double]$LR = 0.0003,
    [int]$Seed = 42,
    [string]$Baselines = '',       # 可选：JSON，形如 {"reasoning-size":0.37,...}
    [switch]$SkipTraining          # 只跑验收，用已有快照
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
Set-Location -LiteralPath $root

function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function SaveJson($Value, [string]$Path) {
    if (Test-Path -LiteralPath $Path) { throw "Preserve existing artifact: $Path" }
    $Value | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $Path -Encoding utf8
}
function Run([string]$Name, [string[]]$Arguments, [string]$Log) {
    & $binary @Arguments *> $Log
    if ($LASTEXITCODE -ne 0) { throw "$Name failed; inspect $Log" }
}
function ReadScore([string]$RawPath, [string]$Key) {
    $report = Get-Content -LiteralPath $RawPath -Raw | ConvertFrom-Json
    $correct = 0; $total = 0; $format = 0
    foreach ($prop in $report.scores.PSObject.Properties) {
        $correct += $prop.Value.correct; $total += $prop.Value.total; $format += $prop.Value.format
    }
    $groupsCorrect = $null; $groupsTotal = $null
    if ($report.scene_consistency) {
        $gc = 0; $gt = 0
        foreach ($prop in $report.scene_consistency.PSObject.Properties) {
            $gc += $prop.Value.correct_groups; $gt += $prop.Value.total_groups
        }
        $groupsCorrect = $gc; $groupsTotal = $gt
    }
    return [ordered]@{ key = $Key; correct = $correct; total = $total; format = $format
        groups_correct = $groupsCorrect; groups_total = $groupsTotal
        rate = if ($total -gt 0) { [math]::Round($correct / $total, 4) } else { 0 } }
}

if (-not (Test-Path -LiteralPath $Source)) { throw "Missing warm-start checkpoint: $Source" }
if (-not (Test-Path -LiteralPath $Corpus)) { throw "Missing corpus: $Corpus" }
if ($Steps -gt $MaxSteps) { throw "Steps $Steps exceeds MaxSteps $MaxSteps" }
if (-not $SkipTraining -and (Test-Path -LiteralPath $Run)) { throw "Preserve existing run directory: $Run" }

$sourceConfig = (Get-Content -LiteralPath $Source -Raw | ConvertFrom-Json).config
if ($sourceConfig.vocab_size -ne 4161) {
    throw "Source vocabulary is $($sourceConfig.vocab_size); this script requires the 4,161 unified vocabulary warm start"
}
if (-not (Test-Path -LiteralPath 'data/vocab/unified-v1/vocabulary.txt')) { throw 'Missing unified vocabulary file' }
if (-not (Test-Path -LiteralPath 'data/persona/dev.jsonl')) { throw 'Missing persona dev set' }
if (-not (Test-Path -LiteralPath 'data/elementary/eval.jsonl')) { throw 'Missing elementary eval set' }

if (-not (Test-Path -LiteralPath $Run)) { New-Item -ItemType Directory -Path $Run | Out-Null }
$binary = Join-Path $Run 'tinygpt.exe'
& go build -o $binary .
if ($LASTEXITCODE -ne 0) { throw 'build failed' }

$rowCount = (Get-Content -LiteralPath $Corpus | Measure-Object -Line).Lines
$epochs = [math]::Round($Steps * $Batch / $rowCount, 2)

$snapshots = @()
for ($s = $SnapshotEvery; $s -lt $Steps; $s += $SnapshotEvery) { $snapshots += $s }
$snapshots += $Steps

if (-not $SkipTraining) {
    $contract = [ordered]@{
        created_utc        = [DateTime]::UtcNow.ToString('o')
        question           = 'Can the 4,161-vocab warm start be resumed on the unified corpus without losing any single capability?'
        source_checkpoint  = $Source
        source_sha256      = Digest $Source
        source_vocab       = $sourceConfig.vocab_size
        corpus             = $Corpus
        corpus_sha256      = Digest $Corpus
        corpus_rows        = $rowCount
        steps              = $Steps
        batch              = $Batch
        workers            = $Workers
        learning_rate      = $LR
        seed               = $Seed
        epochs             = $epochs
        snapshots          = $snapshots
        initialization     = 'extend-vocab -target-vocab warm start (legacy weights kept, untrained output columns zeroed)'
        acceptance         = 'each capability >= 90% of its standalone baseline; any capability at zero or collapsed fails the run'
        deployment         = $false
    }
    SaveJson $contract (Join-Path $Run 'contract.json')

    $argsTrain = [string[]]@(
        'train-chat', '-data', $Corpus, '-init', $Source, '-tokenizer-from-init',
        '-persona', 'data/persona/rabbit.json', '-dim', '64', '-layers', '3',
        '-batch', "$Batch", '-workers', "$Workers", '-lr', "$LR", '-seed', "$Seed",
        '-steps', "$Steps", '-log-every', '2000', '-save-every', "$SnapshotEvery",
        '-loss-samples', '96', '-fast-kernel',
        '-out', (Join-Path $Run ("step{0:D6}.json" -f $Steps))
    )
    Run 'resume training' $argsTrain (Join-Path $Run 'train.log')
}

# ---- 分能力验收 ----
# 常识问答的评测用例需要转成 evaluate 期望的 ReasonCase 结构。
$elemCases = Join-Path $Run 'elementary-eval.proof.jsonl'
if (-not (Test-Path -LiteralPath $elemCases)) {
    Get-Content -LiteralPath 'data/elementary/eval.jsonl' | ForEach-Object {
        $o = $_ | ConvertFrom-Json
        [ordered]@{
            id = "elem-$($o.group)"; category = 'elementary'; task = 'elementary'
            difficulty = 'basic'; question = $o.question; answer = $o.answer; group = $o.group
        } | ConvertTo-Json -Compress
    } | Set-Content -LiteralPath $elemCases -Encoding utf8
}

$sizeDev = 'data/reasoning-expansion/v4-all-kinds-v2/size-dev.proof.jsonl'
$infoDev = 'data/reasoning-expansion/v4-all-kinds-v2/information-dev.proof.jsonl'

$summary = [ordered]@{
    schema          = 'unified-resume-v1'
    contract_sha256 = if (Test-Path (Join-Path $Run 'contract.json')) { Digest (Join-Path $Run 'contract.json') } else { '' }
    epochs          = $epochs
    evaluations     = @()
    essays          = 'not evaluated: data/essays/bnu_eval.txt has no automatic scorer in this repository'
    persona_note    = 'data/persona/dev.jsonl has only 12 rows; treat the result as indicative, not a holdout estimate'
    deployment      = $false
}
foreach ($step in $snapshots) {
    $model = if ($step -eq $Steps) { Join-Path $Run ("step{0:D6}.json" -f $Steps) }
             else { Join-Path $Run ("step{0:D6}-step{1:D6}.json" -f $Steps, $step) }
    if (-not (Test-Path -LiteralPath $model)) { continue }
    $tag = "step$('{0:D6}' -f $step)"

    Run "eval size $tag" @('eval-reasoning', '-model', $model, '-cases', $sizeDev, '-training', $Corpus,
        '-persona', 'data/persona/rabbit.json', '-answer-format', 'proof', '-tokens', '64',
        '-out', (Join-Path $Run "$tag-size.raw.json")) (Join-Path $Run "$tag-size.eval.log")
    Run "eval information $tag" @('eval-reasoning', '-model', $model, '-cases', $infoDev, '-training', $Corpus,
        '-persona', 'data/persona/rabbit.json', '-answer-format', 'proof', '-tokens', '64',
        '-out', (Join-Path $Run "$tag-information.raw.json")) (Join-Path $Run "$tag-information.eval.log")
    Run "eval elementary $tag" @('eval-reasoning', '-model', $model, '-cases', $elemCases, '-training', $Corpus,
        '-persona', 'data/persona/rabbit.json', '-answer-format', 'raw', '-tokens', '16',
        '-out', (Join-Path $Run "$tag-elementary.raw.json")) (Join-Path $Run "$tag-elementary.eval.log")
    Run "eval persona $tag" @('eval-chat', '-model', $model, '-persona', 'data/persona/rabbit.json',
        '-cases', 'data/persona/dev.jsonl', '-out', (Join-Path $Run "$tag-persona.raw.json")) (Join-Path $Run "$tag-persona.eval.log")

    foreach ($item in @(
        @{ key = "$tag/reasoning-size"; path = (Join-Path $Run "$tag-size.raw.json") },
        @{ key = "$tag/reasoning-information"; path = (Join-Path $Run "$tag-information.raw.json") },
        @{ key = "$tag/elementary"; path = (Join-Path $Run "$tag-elementary.raw.json") }
    )) {
        $summary.evaluations += ReadScore $item.path $item.key
    }
    $persona = Get-Content -LiteralPath (Join-Path $Run "$tag-persona.raw.json") -Raw | ConvertFrom-Json
    $pPassed = 0; $pTotal = 0
    foreach ($prop in $persona.scores.PSObject.Properties) { $pPassed += $prop.Value.passed; $pTotal += $prop.Value.total }
    $summary.evaluations += [ordered]@{ key = "$tag/persona"; correct = $pPassed; total = $pTotal; format = $pTotal
        groups_correct = $null; groups_total = $null
        rate = if ($pTotal -gt 0) { [math]::Round($pPassed / $pTotal, 4) } else { 0 } }
}
SaveJson $summary (Join-Path $Run 'summary.json')

# ---- 与单独训练基线比较 ----
if ($Baselines -ne '' -and (Test-Path -LiteralPath $Baselines)) {
    $base = Get-Content -LiteralPath $Baselines -Raw | ConvertFrom-Json
    $failures = @()
    foreach ($row in $summary.evaluations) {
        $capability = ($row.key -split '/')[-1]
        $key = if ($capability -like 'reasoning-*') { $capability } else { $capability }
        if ($base.PSObject.Properties.Name -contains $key) {
            $floor = [double]$base.$key * 0.9
            if ($row.rate -lt $floor) { $failures += "$($row.key): $($row.rate) < 90% of $($base.$key)" }
            if ($row.rate -eq 0) { $failures += "$($row.key): zero rate" }
        }
    }
    if ($failures.Count -gt 0) {
        $failures | ForEach-Object { Write-Output "FAIL $_" }
        throw 'Acceptance failed: at least one capability dropped below its baseline floor'
    }
    Write-Output 'ACCEPTANCE-PASS'
} else {
    Write-Output 'No baselines file supplied; reporting raw numbers only'
}

Write-Output "Completed unified resume run: $Run (epochs=$epochs steps=$Steps rows=$rowCount)"
Write-Output 'Not evaluated: essay generation (no automatic scorer), and any capability without a baseline floor.'
