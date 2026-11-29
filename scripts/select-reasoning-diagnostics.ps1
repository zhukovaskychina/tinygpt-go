param([string]$Root = 'out/reasoning-expansion/v2')
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
if (-not [IO.Path]::IsPathRooted($Root)) { $Root=Join-Path $projectRoot $Root }
function Digest([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
$manifestPath=Join-Path $projectRoot 'data/reasoning-expansion/v2/manifest.json'
$manifestHash=Digest $manifestPath
if($manifestHash -ne 'cfa8e975a27183edaa8daa49ab17ed6900212956689bf44b267510be627edc9a'){throw 'This selection is limited to the frozen v2 experiment.'}
$manifest=Get-Content -LiteralPath $manifestPath -Raw -Encoding utf8 | ConvertFrom-Json
$sharedBinary=$null
$sharedPersona=$null
$expected=@('size-direct-s42','size-proof-s42','size-direct-s43','information-direct-s42','information-proof-s42','information-direct-s43')
$candidates=@()
foreach($name in $expected) {
    $summaryPath=Join-Path $Root "$name/summary.json"
    if(-not(Test-Path -LiteralPath $summaryPath)){throw "Incomplete predeclared arm: $name"}
    $summary=Get-Content -LiteralPath $summaryPath -Raw -Encoding utf8 | ConvertFrom-Json
    if($summary.status -ne 'completed' -or $null -eq $summary.selected){throw "Arm $name has status $($summary.status)"}
    if($summary.sealed_test_opened -or $summary.configuration.sealed_test_opened){throw 'Selection must precede sealed evaluation.'}
    if($summary.configuration.data_manifest_sha256 -ne $manifestHash){throw "Frozen dataset mismatch: $name"}
    $configuration=$summary.configuration
    $tuple=$name.Split('-')
    $expectedSeed=[long]$tuple[2].Substring(1)
    $expectedBudget=if($tuple[1] -eq 'proof'){1000}else{3000}
    if($configuration.task -ne $tuple[0] -or $configuration.answer_format -ne $tuple[1] -or $configuration.seed -ne $expectedSeed){throw "Mislabelled experiment: $name"}
    $settings=@{max_steps=$expectedBudget;evaluation_interval=500;min_early_stop_step=1000;dim=64;layers=3;heads=4;context=4096;batch=8;workers=4;lr=0.001;final_answer_weight=1}
    foreach($key in $settings.Keys){if($configuration.$key -ne $settings[$key]){throw "Predeclared setting mismatch: $name/$key"}}
    if($configuration.init_sha256 -ne '3f1f869504750bdf11b2601f4049ca21ae21dffbc2ac847b6367670715c157dc'){throw "Warm-start mismatch: $name"}
    if($null -eq $sharedBinary){$sharedBinary=$configuration.executable_sha256;$sharedPersona=$configuration.persona_sha256}
    if($configuration.executable_sha256 -ne $sharedBinary -or $configuration.persona_sha256 -ne $sharedPersona){throw "Shared binary/persona mismatch: $name"}
    foreach($split in @('train','dev')) {
        $fileName="$($tuple[0])-$split.$($tuple[1]).jsonl"
        $inputPath=if($split -eq 'train'){$configuration.data}else{$configuration.dev}
        $inputHash=if($split -eq 'train'){$configuration.data_sha256}else{$configuration.dev_sha256}
        if($inputHash -ne $manifest.files.PSObject.Properties[$fileName].Value.sha256 -or (Digest $inputPath) -ne $inputHash){throw "Frozen input mismatch: $name/$split"}
    }
    $candidate=$summary.selected
    if($summary.completed_steps -lt 1000 -or $summary.completed_steps -gt $expectedBudget -or $candidate.step -lt 500 -or $candidate.step -gt $summary.completed_steps -or $candidate.step%500 -ne 0){throw "Invalid experiment progress: $name"}
    if((Digest $candidate.model) -ne $candidate.model_sha256 -or (Digest $candidate.state) -ne $candidate.state_sha256){throw "Model/state changed: $name"}
    $candidates += [pscustomobject]@{
        trial=$name;task=$summary.configuration.task;format=$summary.configuration.answer_format;seed=$summary.configuration.seed
        completed_steps=$summary.completed_steps;stop_reason=$summary.stop_reason;selected_step=$candidate.step
        model=$candidate.model;model_sha256=$candidate.model_sha256;state=$candidate.state;state_sha256=$candidate.state_sha256
        train=$candidate.train;dev=$candidate.dev;elapsed_seconds=$summary.seconds
        training_data=$summary.configuration.data;training_sha256=$summary.configuration.data_sha256
        dev_data=$summary.configuration.dev;dev_sha256=$summary.configuration.dev_sha256
        persona=(Join-Path $projectRoot 'data/persona/rabbit.json');persona_sha256=$summary.configuration.persona_sha256
        executable_sha256=$summary.configuration.executable_sha256;init_sha256=$summary.configuration.init_sha256
    }
}
$selected=[ordered]@{}
foreach($task in @('size','information')) {
    $ranked=@($candidates | Where-Object {$_.task -eq $task} | Sort-Object `
        @{Expression={$_.dev.correct};Descending=$true}, `
        @{Expression={$_.dev.minimum_recall};Descending=$true}, `
        @{Expression={$_.selected_step};Ascending=$true}, `
        @{Expression={if($_.format -eq 'direct'){0}else{1}};Ascending=$true}, `
        @{Expression={$_.seed};Ascending=$true})
    $winner=$ranked[0]
    $gate=$winner.completed_steps -ge 1000 -and $winner.train.total -gt 0 -and $winner.train.correct/[double]$winner.train.total -ge 0.99 -and $winner.dev.minimum_recall -ge 0.95
    $selected[$task]=[ordered]@{candidate=$winner;foundation_gate=$gate;ranked_trials=@($ranked.trial)}
}
$report=[ordered]@{
    selected_utc=[DateTime]::UtcNow.ToString('o');data_manifest_sha256=$manifestHash
    criterion='dev correct; minimum class recall; fewer selected updates; direct format; lower sampler seed'
    sealed_predictions_read=$false;selected=$selected;candidates=$candidates
}
$out=Join-Path $Root 'selection.json'
if(Test-Path -LiteralPath $out){throw "Preserving existing selection: $out"}
$report | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $out -Encoding utf8
foreach($task in @('size','information')) {
    $entry=$selected[$task];$winner=$entry.candidate
    Write-Output "$task selected=$($winner.trial) step=$($winner.selected_step) dev=$($winner.dev.correct)/$($winner.dev.total) min_recall=$($winner.dev.minimum_recall) gate=$($entry.foundation_gate)"
}
Write-Output "Wrote $out before sealed evaluation."
