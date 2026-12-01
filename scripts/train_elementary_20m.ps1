param(
    [string]$Init = 'out/elementary-20m/init.json',
    [string]$Data = 'data/mixed-7m/v1/train.jsonl',
    [string]$Out = 'out/elementary-20m/run1.json',
    [int]$Epochs = 10,
    [int]$Batch = 256,
    [double]$Lr = 0.0003,
    [int]$Steps = 0,
    [int]$SaveEvery = 0,
    [switch]$Remote,
    [switch]$Smoke,
    [switch]$Download
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)

function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }

$persona = 'data/reasoning-single-fact-semantic/v2/persona.json'
$mixedDir = 'data/mixed-7m/v1'
$genDir = 'data/generalization-7m/v1'
foreach ($path in @($Init, $Data, $persona, 'tools/torch_train.py', 'tools/torch_gpt.py',
                    'scripts/evaluate_elementary.py', "$mixedDir/dev.jsonl", "$mixedDir/gen.jsonl")) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing input: $path" }
}
$rows = (Get-Content -LiteralPath $Data -ReadCount 100000 | ForEach-Object { $_.Count } | Measure-Object -Sum).Sum
if ($Steps -le 0) { $Steps = [int]($Epochs * $rows / $Batch) }
if ($SaveEvery -le 0) { $SaveEvery = [int][Math]::Max(500, $Steps / 10) }
if ($Smoke) { $Steps = 5; $SaveEvery = 0; $Batch = [Math]::Min($Batch, 8) }
Write-Output "rows=$rows steps=$Steps batch=$Batch lr=$Lr init=$Init save_every=$SaveEvery"

if (-not $Remote) {
    $python = 'python'
    if (-not (Get-Command $python -ErrorAction SilentlyContinue)) { throw 'Local python with torch is required; use -Remote on the GPU box.' }
    & $python -u tools/torch_train.py --init $Init --data $Data --out $Out --persona $persona `
        --steps $Steps --batch $Batch --lr $Lr --seed 42 --log-every 200 --save-every $SaveEvery `
        --sampler rows --loss-normalization sample
    if ($LASTEXITCODE -ne 0) { throw 'Local training failed.' }
    exit 0
}

$key = 'C:\Users\zx187\.ssh\tinygpt_gpu_ed25519'
$hostAddr = 'root@connect.cqa1.seetacloud.com'
$port = 33090
$remoteDir = '/root/runs/elementary-20m'
$bundle = Join-Path $env:TEMP 'elementary-20m-bundle.tar.xz'
$stage = Join-Path $env:TEMP 'elementary-20m-stage'
foreach ($p in @($bundle, $stage)) { if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p -Recurse -Force } }
New-Item -ItemType Directory -Path "$stage/tools" -Force | Out-Null
New-Item -ItemType Directory -Path "$stage/scripts" -Force | Out-Null

Copy-Item -LiteralPath $Init -Destination "$stage/init.json"
if ($Smoke) {
    & python -I -c "import itertools,sys; src=open(sys.argv[1],encoding='utf-8'); dst=open(sys.argv[2],'w',encoding='utf-8'); dst.writelines(itertools.islice(src,2000)); dst.close()" $Data "$stage/train.jsonl"
} else {
    Copy-Item -LiteralPath $Data -Destination "$stage/train.jsonl"
}
Copy-Item -LiteralPath "$mixedDir/dev.jsonl" -Destination "$stage/dev.jsonl"
Copy-Item -LiteralPath "$mixedDir/gen.jsonl" -Destination "$stage/gen.jsonl"
New-Item -ItemType Directory -Path "$stage/generalization" -Force | Out-Null
Copy-Item -Path "$genDir/*.jsonl" -Destination "$stage/generalization/"
Copy-Item -LiteralPath $persona -Destination "$stage/persona.json"
Copy-Item -LiteralPath 'tools/torch_gpt.py' -Destination "$stage/tools/torch_gpt.py"
Copy-Item -LiteralPath 'tools/torch_train.py' -Destination "$stage/tools/torch_train.py"
Copy-Item -LiteralPath 'scripts/evaluate_elementary.py' -Destination "$stage/scripts/evaluate_elementary.py"

# Local checksum manifest, verified again after extraction on the GPU.
$lines = Get-ChildItem -LiteralPath $stage -Recurse -File | ForEach-Object {
    $rel = $_.FullName.Substring($stage.Length + 1).Replace('\', '/')
    if ($rel -ne 'checksums.sha256') { "$(Digest $_.FullName)  $rel" }
}
[IO.File]::WriteAllText("$stage/checksums.sha256", (($lines -join "`n") + "`n"), [Text.Encoding]::ASCII)
Push-Location $stage
& tar -cJf '../elementary-20m-bundle.tar.xz' .
Pop-Location
Write-Output "bundle=$bundle size=$([Math]::Round((Get-Item -LiteralPath $bundle).Length / 1MB, 1))MB"

& scp -i $key -P $port -o BatchMode=yes $bundle "$($hostAddr):$remoteDir.tar.xz"
if ($LASTEXITCODE -ne 0) { throw 'Upload failed.' }
& ssh -i $key -p $port -o BatchMode=yes $hostAddr "rm -rf $remoteDir && mkdir -p $remoteDir && tar -xJf $remoteDir.tar.xz -C $remoteDir && cd $remoteDir && sha256sum -c checksums.sha256"
if ($LASTEXITCODE -ne 0) { throw 'Remote checksum verification failed.' }

$started = (Get-Date).ToString('s')
$meta = [ordered]@{
    started = $started
    init_sha256 = Digest $Init
    train_sha256 = Digest $Data
    rows = $rows
    steps = $Steps
    batch = $Batch
    lr = $Lr
    save_every = $SaveEvery
    sampler = 'rows'
    loss_normalization = 'sample'
}
$meta | ConvertTo-Json | Set-Content -LiteralPath "$stage/run-meta.json" -Encoding utf8
& scp -i $key -P $port -o BatchMode=yes "$stage/run-meta.json" "$($hostAddr):$remoteDir/run-meta.json"
if ($LASTEXITCODE -ne 0) { throw 'Meta upload failed.' }

$cmd = "cd $remoteDir && nohup /root/miniconda3/bin/python -u tools/torch_train.py --init init.json --data train.jsonl --out run1.json --persona persona.json --steps $Steps --batch $Batch --lr $Lr --seed 42 --log-every 200 --save-every $SaveEvery --sampler rows --loss-normalization sample > train.log 2>&1 & echo started"
& ssh -i $key -p $port -o BatchMode=yes $hostAddr $cmd
if ($LASTEXITCODE -ne 0) { throw 'Remote start failed.' }

Start-Sleep -Seconds 30
& ssh -i $key -p $port -o BatchMode=yes $hostAddr "tail -n 5 $remoteDir/train.log; ls -la $remoteDir/run1.json* 2>/dev/null | tail -3"
Write-Output "monitor: ssh -i $key -p $port $hostAddr `"tail -f $remoteDir/train.log`""
if ($Download) {
    & scp -i $key -P $port -o BatchMode=yes "$($hostAddr):$remoteDir/run1.json" $Out
    if ($LASTEXITCODE -ne 0) { throw 'Download failed.' }
    Write-Output "downloaded $Out sha256=$(Digest $Out)"
}
