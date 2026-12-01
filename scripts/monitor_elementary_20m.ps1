param([int]$Lines = 20)
$ErrorActionPreference = 'Stop'
$key = 'C:\Users\zx187\.ssh\tinygpt_gpu_ed25519'
$hostAddr = 'root@connect.cqa1.seetacloud.com'
$port = 33090
$remoteDir = '/root/runs/elementary-20m'
$remote = @"
echo '=== train.log tail ==='; tail -n $Lines $remoteDir/train.log 2>/dev/null
echo '=== checkpoints (newest first) ==='; ls -lt $remoteDir/run1.json.step*.json 2>/dev/null | head -12
echo '=== process ==='; ps aux | grep torch_train | grep -v grep
echo '=== gpu ==='; nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader
echo '=== meta ==='; cat $remoteDir/run-meta.json 2>/dev/null
"@
& ssh -i $key -p $port -o BatchMode=yes $hostAddr $remote
