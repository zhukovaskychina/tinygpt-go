param()
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$binary='out/tinygpt-v3-loss.exe'
$run='out/reasoning-expansion/v4-all-kinds-2000-step-v1'
$checkpoint="$run/step002000.json"
$train='data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl'
$persona='data/persona/rabbit.json'
$dataRoot='data/reasoning-expansion/v4-all-kinds-v2'

function RunEval([string]$Name,[string]$Cases) {
    $out="$run/$Name.raw.json"
    $log="$run/$Name.recovered.eval.log"
    if(Test-Path -LiteralPath $out) { throw "Preserve existing report: $out" }
    $evalArguments=[string[]]@(
        'eval-reasoning','-model',$checkpoint,'-cases',$Cases,'-training',$train,
        '-persona',$persona,'-answer-format','proof','-tokens','64','-out',$out
    )
    & $binary @evalArguments *> $log
    if($LASTEXITCODE -ne 0) { throw "Evaluation failed; preserve and inspect $log" }
}

if(-not (Test-Path -LiteralPath $checkpoint)) { throw 'Missing step-2000 checkpoint.' }
RunEval 'size-dev' "$dataRoot/size-dev.proof.jsonl"
RunEval 'information-dev' "$dataRoot/information-dev.proof.jsonl"
RunEval 'size-test-diagnostic' "$dataRoot/size-test.proof.jsonl"
RunEval 'information-test-diagnostic' "$dataRoot/information-test.proof.jsonl"

$note=[ordered]@{
    recovery='explicit string-array arguments; original failed size-dev.eval.log preserved'
    checkpoint=$checkpoint
    checkpoint_sha256=(Get-FileHash -LiteralPath $checkpoint -Algorithm SHA256).Hash.ToLowerInvariant()
    generated_reports=@("$run/size-dev.raw.json","$run/information-dev.raw.json","$run/size-test-diagnostic.raw.json","$run/information-test-diagnostic.raw.json")
    all_model_calls_succeeded=$true
    diagnostic_test_opened=$true
}
$note | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath "$run/evaluation-recovery.json" -Encoding utf8
& python -B -X utf8 scripts\summarize_reasoning_step_continuation.py --out "$run/analysis.json" | Out-Null
if($LASTEXITCODE -ne 0) { throw 'Offline continuation aggregation failed.' }
