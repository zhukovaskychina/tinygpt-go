# 使用普通脚本参数，避免 PowerShell 把 Go 的 -out 当作 -OutVariable/-OutBuffer。
$Arguments = @($args)

$ErrorActionPreference = 'Stop'
$goCommand = Get-Command go -ErrorAction SilentlyContinue
if ($goCommand) {
    $goExecutable = $goCommand.Source
} else {
    $sdkRoot = Join-Path $env:USERPROFILE 'go'
    $sdk = Get-ChildItem -LiteralPath $sdkRoot -Directory -Filter 'go1.*' -ErrorAction SilentlyContinue |
        Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'bin/go.exe') } |
        Sort-Object { [version]$_.Name.Substring(2) } -Descending |
        Select-Object -First 1
    if (-not $sdk) { throw 'Go SDK not found. Add Go to PATH or configure the SDK in GoLand.' }
    $goExecutable = Join-Path $sdk.FullName 'bin/go.exe'
}

Push-Location $PSScriptRoot
try {
    & $goExecutable run . @Arguments
    $result = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $result
