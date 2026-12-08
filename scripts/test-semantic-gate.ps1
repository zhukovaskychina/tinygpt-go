param([string]$Runner = (Join-Path $PSScriptRoot '_archive/2026-11-29-go-trainer/train-reasoning-semantic-stage.ps1'))
$ErrorActionPreference='Stop'
$tokens=$null;$errors=$null
$ast=[Management.Automation.Language.Parser]::ParseFile([IO.Path]::GetFullPath($Runner),[ref]$tokens,[ref]$errors)
if($errors.Count){throw 'Runner parse failed'}
$functions=@($ast.FindAll({param($node) $node -is [Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Test-FoundationGate'},$true))
if($functions.Count -ne 1){throw 'Expected isolated foundation function'}
# Execute only this audited, self-contained function; never the stage body.
Invoke-Expression $functions[0].Extent.Text
function Selected([int]$Correct,[int]$Total,[double]$TrainMin,[double]$DevMin){
    return [pscustomobject]@{train=[pscustomobject]@{correct=$Correct;total=$Total;minimum_recall=$TrainMin};dev=[pscustomobject]@{minimum_recall=$DevMin}}
}
function Assert-Gate($Value,[int]$Step,[bool]$Expected,[string]$Name){
    $actual=[bool](Test-FoundationGate $Value $Step)
    if($actual -ne $Expected){throw "$Name returned $actual, expected $Expected"}
    Write-Output "PASS $Name"
}
Assert-Gate (Selected 199 200 .99 .95) 1000 $true 'all exact boundaries met'
Assert-Gate (Selected 199 200 .8 1) 1000 $false 'raw accuracy cannot hide weak training class'
Assert-Gate (Selected 197 200 1 1) 1000 $false 'overall training threshold'
Assert-Gate (Selected 199 200 .9899 1) 1000 $false 'training class boundary'
Assert-Gate (Selected 199 200 1 .9499) 1000 $false 'development class boundary'
Assert-Gate (Selected 199 200 1 1) 500 $false 'minimum completed updates'
Assert-Gate (Selected 0 0 1 1) 1000 $false 'empty training denominator'
Assert-Gate $null 1000 $false 'no selected checkpoint'
