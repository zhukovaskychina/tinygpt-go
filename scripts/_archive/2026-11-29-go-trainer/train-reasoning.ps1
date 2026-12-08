$ErrorActionPreference = 'Stop'
$previousGc = [Environment]::GetEnvironmentVariable('GOGC', 'Process')
Push-Location (Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)))
function Invoke-TinyGpt {
    & ./run.ps1 @args
    if ($LASTEXITCODE -ne 0) { throw 'TinyGPT command failed' }
}
try {
    New-Item -ItemType Directory -Force -Path out | Out-Null
    # Archived input files reproduce the actual development history.
    Invoke-TinyGpt train-chat -data data/reasoning-v2/stage1.jsonl -vocab data/reasoning-v2/vocabulary.txt -loss-samples 96 -dim 64 -layers 2 -steps 5000 -lr '0.002' -save-every 2500 -out out/reasoning-stage1.json
    Invoke-TinyGpt train-chat -data data/reasoning-v3/stage1.jsonl -vocab data/reasoning/vocabulary.txt -init out/reasoning-stage1.json -loss-samples 96 -dim 64 -layers 2 -steps 4000 -lr '0.001' -final-answer-weight 8 -save-every 2000 -out out/reasoning-stage1-weighted.json
    Invoke-TinyGpt train-chat -data data/reasoning-v4/stage1.jsonl -vocab data/reasoning/vocabulary.txt -init out/reasoning-stage1-weighted.json -loss-samples 96 -dim 64 -layers 2 -steps 4000 -lr '0.001' -final-answer-weight 8 -save-every 2000 -out out/reasoning-stage1-varied.json
    Invoke-TinyGpt train-chat -data data/reasoning/stage1.jsonl -vocab data/reasoning/vocabulary.txt -init out/reasoning-stage1-varied.json -loss-samples 96 -dim 64 -layers 2 -steps 5000 -lr '0.001' -final-answer-weight 8 -save-every 2500 -out out/reasoning-stage1-proof.json
    Invoke-TinyGpt train-chat -data data/reasoning/decision-stage1.jsonl -vocab data/reasoning/vocabulary.txt -init out/reasoning-stage1-proof.json -grow-layer -loss-samples 96 -dim 64 -layers 3 -steps 5000 -lr '0.001' -final-answer-weight 16 -save-every 2500 -out out/reasoning-decision-stage1.json
    $env:GOGC = '200'
    Invoke-TinyGpt train-chat -data data/reasoning/decision-stage1.jsonl -vocab data/reasoning/vocabulary.txt -init out/reasoning-decision-stage1.json -loss-samples 96 -dim 64 -layers 3 -steps 800 -batch 8 -workers 4 -lr '0.001' -final-answer-weight 16 -save-every 400 -out out/reasoning-batch-stage1.json
    Invoke-TinyGpt train-chat -data data/reasoning/decision-stage2.jsonl -vocab data/reasoning/vocabulary.txt -init out/reasoning-batch-stage1.json -loss-samples 96 -dim 64 -layers 3 -steps 800 -batch 8 -workers 4 -lr '0.0008' -final-answer-weight 16 -save-every 400 -out out/reasoning-batch-stage2.json
    Invoke-TinyGpt eval-reasoning -model out/reasoning-batch-stage2.json -out out/reasoning-batch-stage2-dev.json
    Invoke-TinyGpt train-chat -data data/reasoning/decision-train.jsonl -vocab data/reasoning/vocabulary.txt -init out/reasoning-batch-stage2.json -loss-samples 96 -dim 64 -layers 3 -steps 1000 -batch 8 -workers 4 -lr '0.0008' -final-answer-weight 16 -save-every 500 -out out/reasoning-batch-stage3.json
    Invoke-TinyGpt eval-reasoning -model out/reasoning-batch-stage3-step000500.json -out out/reasoning-batch-stage3-step000500-dev.json
    Invoke-TinyGpt eval-reasoning -model out/reasoning-batch-stage3.json -out out/reasoning-batch-stage3-dev.json
    & ./scripts/select-reasoning.ps1
    Invoke-TinyGpt eval-reasoning -model out/reasoning-4k.json -cases data/reasoning/test.jsonl -out out/reasoning-test-final.json
    Invoke-TinyGpt eval-reasoning -model out/reasoning-4k.json -cases data/reasoning/test.jsonl -random -per-group 10 -out out/reasoning-random-test.json
    foreach ($name in @('ablation-no-noise', 'ablation-seen-words', 'ablation-renamed')) {
        Invoke-TinyGpt eval-reasoning -model out/reasoning-4k.json -cases "data/reasoning/$name.jsonl" -out "out/reasoning-$name.json"
    }
}
finally {
    if ($null -eq $previousGc) { Remove-Item Env:GOGC -ErrorAction SilentlyContinue } else { $env:GOGC = $previousGc }
    Pop-Location
}
