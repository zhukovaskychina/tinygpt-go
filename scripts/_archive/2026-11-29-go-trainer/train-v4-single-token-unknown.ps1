param()
$ErrorActionPreference='Stop'
$root=Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
Set-Location -LiteralPath $root
function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function SaveJson($Value,[string]$Path) {
    if(Test-Path -LiteralPath $Path) { throw "Preserve existing artifact: $Path" }
    $Value | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $Path -Encoding utf8
}
function Run([string]$Name,[string[]]$Arguments,[string]$Log) {
    & $binary @Arguments *> $Log
    if($LASTEXITCODE -ne 0) { throw "$Name failed; preserve and inspect $Log" }
}
function Evaluate([string]$Name,[string]$Cases) {
    Run "eval $Name" @(
        'eval-reasoning','-model',"$run/step001000.json",'-cases',$Cases,
        '-training',$training,'-persona',$persona,'-answer-format','proof','-tokens','64',
        '-out',"$run/$Name.raw.json"
    ) "$run/$Name.eval.log"
}
$run='out/reasoning-expansion/v4-single-token-unknown-v1'
$dataDir='data/reasoning-expansion/v4-single-token-unknown-v1'
$init='out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json'
$proofControl='out/reasoning-expansion/v4-lr003-1000step-v1/step001000.json'
$sourceTrain='data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl'
$training="$dataDir/train.jsonl"
$sizeDev="$dataDir/size-dev.jsonl"
$infoDev="$dataDir/information-dev.jsonl"
$persona='data/persona/rabbit.json'
$sourceSize='data/reasoning-expansion/v4-all-kinds-v2/size-dev.proof.jsonl'
$sourceInfo='data/reasoning-expansion/v4-all-kinds-v2/information-dev.proof.jsonl'
$binary='out/reasoning-expansion/v4-answer-span-balance-v1/tinygpt.exe'
$expected=@{
    $init='f298e0bd42b182072d40a2edef5633bf4d2c3bffead129cb2f594b5f800a5d6b'
    $proofControl='2ef26d0b57a586848c307bf68ab848bf968be8a2743017aee2a9484fdd38e08a'
    $sourceTrain='8516d229fa7f39aeccaa15ace94e317c314818c4db8d4cece9f89d5cbcc44efd'
    $sourceSize='cf033e27d574c9d004577d2af78103b549e667d4ef5f69c4f75b0eb18480a442'
    $sourceInfo='62d86f29c5443406368088527554516da01f528b796af69403fa2a468f0e02d4'
    $persona='14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51'
    $binary='49aba71a7c334058383654143275610a395a8c9c2dab18a74f42ae8bc4c0da2b'
}
foreach($path in $expected.Keys) {
    if(-not (Test-Path -LiteralPath $path)) { throw "Missing pinned artifact: $path" }
    if((Digest $path) -ne $expected[$path]) { throw "Pinned artifact changed: $path" }
}
if(Test-Path -LiteralPath $run) { throw 'Preserve existing experiment output.' }
New-Item -ItemType Directory -Path $run | Out-Null
if(-not (Test-Path -LiteralPath "$dataDir/audit.json")) {
    & python -B -X utf8 'scripts/prepare_v4_single_token_unknown.py' *> "$run/data-prepare.log"
    if($LASTEXITCODE -ne 0) { throw 'Unknown-alias data derivation failed.' }
} else {
    'Reusing derived data; validated against source hashes below.' | Set-Content "$run/data-prepare.log" -Encoding utf8
}
$audit=Get-Content "$dataDir/audit.json" -Raw | ConvertFrom-Json
foreach($name in @('train','size-dev','information-dev')) {
    $derived=Join-Path $root ($audit.files.$name.derived -replace '/','\')
    if((Digest $derived) -ne $audit.files.$name.derived_sha256) { throw "Derived data SHA mismatch: $name" }
}
if($audit.files.train.source_sha256 -ne $expected[$sourceTrain] -or $audit.files.'size-dev'.source_sha256 -ne $expected[$sourceSize] -or $audit.files.'information-dev'.source_sha256 -ne $expected[$sourceInfo]) { throw 'Unknown-alias source audit does not match pinned files.' }

$contract=[ordered]@{
    created_utc=[DateTime]::UtcNow.ToString('o')
    hypothesis='The four-character unknown answer is harder to complete than the one-character yes/no labels, reducing reliable class decisions.'
    single_variable='Only unknown answer spelling is encoded as 无; same questions/facts/classes/row order, proof rationale, initialization, seed, sampler and training settings'
    canonical_unknown='无法确定'
    generated_alias='无'
    initial_checkpoint=$init
    initial_checkpoint_sha256=Digest $init
    matched_proof_checkpoint=$proofControl
    matched_proof_checkpoint_sha256=Digest $proofControl
    source_training_sha256=Digest $sourceTrain
    derived_training_sha256=Digest $training
    data_audit_sha256=Digest "$dataDir/audit.json"
    architecture='3 layers / 64 dim / 4 heads / 649 vocabulary / context 4096'
    optimizer='fresh Adam, matching proof control'
    seed=42
    updates=1000
    batch=8
    workers=4
    learning_rate=0.0003
    sampler='uniform task-category then uniform row'
    decode='greedy; proof64; alias normalized only by offline scorer'
    evaluation='fixed size and information development only; no test opened'
    binary_sha256=Digest $binary
    runtime_solver=$false
    deployment=$false
    success_gate='improvement must include nonzero complete counterfactual groups and no unknown-class collapse; accuracy alone is insufficient'
}
SaveJson $contract "$run/contract.json"
$argsTrain=[string[]]@(
    'train-chat','-data',$training,'-persona',$persona,'-init',$init,'-tokenizer-from-init',
    '-dim','64','-layers','3','-batch','8','-workers','4','-lr','0.0003','-seed','42',
    '-steps','1000','-log-every','100','-save-every','500','-loss-samples','96',
    '-final-answer-weight','1','-decision-loss-share','0','-out',"$run/step001000.json"
)
Run 'one-character unknown-label training' $argsTrain "$run/train.log"
Evaluate 'size-dev' $sizeDev
Evaluate 'information-dev' $infoDev
$summary=[ordered]@{
    schema='v4-single-token-unknown-run-v1'
    contract_sha256=Digest "$run/contract.json"
    data_audit_sha256=Digest "$dataDir/audit.json"
    checkpoint_sha256=Digest "$run/step001000.json"
    raw_sha256=@{
        'size-dev'=Digest "$run/size-dev.raw.json"
        'information-dev'=Digest "$run/information-dev.raw.json"
    }
    deployment=$false
}
SaveJson $summary "$run/summary.json"
& python -B -X utf8 'scripts/summarize_v4_single_token_unknown.py'
if($LASTEXITCODE -ne 0) { throw 'Single-token unknown evaluation aggregation failed.' }
Write-Output "Completed bounded unknown-alias target contrast: $run"
