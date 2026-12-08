param([string]$Runner=(Join-Path $PSScriptRoot '_archive/2026-11-29-go-trainer/train-reasoning-fixed-stage.ps1'))
$ErrorActionPreference='Stop'
$tokens=$null;$errors=$null
$ast=[Management.Automation.Language.Parser]::ParseFile([IO.Path]::GetFullPath($Runner),[ref]$tokens,[ref]$errors)
if($errors.Count -or $null -eq $ast.ParamBlock){throw 'Runner parse failed'}
# Bind the real parameter block only. No stage body or model command executes.
$stub=[scriptblock]::Create($ast.ParamBlock.Extent.Text+[Environment]::NewLine+'[pscustomobject]@{steps=$MaxSteps;interval=$EvalEvery}')
$result=& $stub -Task information -MaxSteps 1500 -EvalEvery 1500
if($result.steps -ne 1500 -or $result.interval -ne 1500){throw 'Fixed 1500 block was changed'}
Write-Output 'PASS actual 1500/1500 parameter binding'
$rejected=$false
try{& $stub -Task information -MaxSteps 1500 -EvalEvery 3001|Out-Null}catch{$rejected=$true}
if(-not $rejected){throw 'Out-of-range interval accepted'}
Write-Output 'PASS out-of-range interval rejected'
