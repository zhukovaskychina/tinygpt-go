$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)))
try {
    # Included data; each initialization restores weights and restarts Adam.
    & ./run.ps1 train-chat -data data/persona/train-v2.jsonl -steps 6000 -save-every 1500 -out out/rabbit-v2-4k.json
    if ($LASTEXITCODE -ne 0) { throw 'Stage 1 failed' }
    & ./run.ps1 train-chat -data data/persona/train-v2.jsonl -init out/rabbit-v2-4k.json -lr 0.001 -steps 6000 -save-every 1500 -out out/rabbit-v3-4k.json
    if ($LASTEXITCODE -ne 0) { throw 'Stage 2 failed' }
    & ./run.ps1 train-chat -data data/persona/train-v3.jsonl -vocab data/persona/vocabulary-v2.txt -init out/rabbit-v3-4k.json -lr 0.001 -steps 4500 -loss-samples 128 -save-every 1500 -out out/rabbit-v4-4k.json
    if ($LASTEXITCODE -ne 0) { throw 'Stage 3 failed' }
    & ./run.ps1 train-chat -data data/persona/math-replay.jsonl -vocab data/persona/vocabulary-v2.txt -init out/rabbit-v4-4k.json -lr 0.001 -steps 6000 -loss-samples 128 -save-every 2000 -out out/rabbit-v5-4k.json
    if ($LASTEXITCODE -ne 0) { throw 'Stage 4 failed' }
    & ./run.ps1 train-chat -data data/persona/core-replay.jsonl -vocab data/persona/vocabulary-v2.txt -init out/rabbit-v5-4k.json -lr 0.0005 -steps 3000 -loss-samples 128 -save-every 1500 -out out/rabbit-v6-4k.json
    if ($LASTEXITCODE -ne 0) { throw 'Stage 5 failed' }
    Copy-Item -LiteralPath out/rabbit-v6-4k.json -Destination out/rabbit-chat-4k.json
    & ./run.ps1 extend-vocab -model out/rabbit-chat-4k.json -out out/rabbit-ascii-4k.json
    if ($LASTEXITCODE -ne 0) { throw 'Vocabulary migration failed' }
}
finally { Pop-Location }
