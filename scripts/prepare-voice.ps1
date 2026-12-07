[CmdletBinding()]
param(
    [string]$Go = 'go',
    [ValidateSet('int8', 'fp32')]
    [string]$TtsPrecision = 'fp32',
    [ValidateRange(-1, 102)]
    [int]$Speaker = -1,
    [string]$OutputDir = (Join-Path $PSScriptRoot '../out/voice-runtime')
)

$ErrorActionPreference = 'Stop'
if (-not [Runtime.InteropServices.RuntimeInformation]::IsOSPlatform([Runtime.InteropServices.OSPlatform]::Windows) -or
    [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne [Runtime.InteropServices.Architecture]::X64) {
    throw 'This preparation script targets Windows amd64.'
}
$root = [IO.Path]::GetFullPath($OutputDir)
$source = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../speech-worker'))
$downloads = Join-Path $root 'downloads'
$models = Join-Path $root 'models'
$toolchain = Join-Path $root 'toolchain'
$bin = Join-Path $root 'bin'
$exe = Join-Path $bin 'tinygpt-speech-worker.exe'
$canonicalConfig = Join-Path $root 'worker-config.json'
$alternateConfig = Join-Path $root 'worker-config-int8.json'
$ownerPath = Join-Path $root '.tinygpt-voice-runtime-owner.json'
$ownerName = 'tinygpt-cpu-voice-v1'

function Assert-Hash([string]$Path, [string]$Sha256) {
    $actual = (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash
    if ($actual -ne $Sha256) { throw "SHA256 mismatch for $Path. Expected $Sha256, got $actual." }
}

function Assert-OwnedFile([string]$Path, [string]$Digest, [string]$PreviousDigest = '') {
    if (-not (Test-Path -LiteralPath $Path)) { return }
    $item = Get-Item -LiteralPath $Path -Force
    if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        (-not $Digest -and -not $PreviousDigest)) {
        throw "Unmanaged runtime output $Path. Use a new -OutputDir or move the existing file."
    }
    $actual = (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash
    if ($actual -ne $Digest -and $actual -ne $PreviousDigest) {
        throw "Runtime output $Path differs from its recorded SHA256. Use a new -OutputDir or move the existing file."
    }
}

function Read-OwnedRuntime {
    if (Test-Path -LiteralPath $ownerPath) {
        $item = Get-Item -LiteralPath $ownerPath -Force
        if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Unrecognized runtime ownership marker $ownerPath."
        }
        $state = Get-Content -LiteralPath $ownerPath -Raw | ConvertFrom-Json
        if ($state.owner -ne $ownerName -or $state.schema -ne 1 -or
            $state.executable -notmatch '^[a-fA-F0-9]{64}$' -or
            ($state.previous_executable -and $state.previous_executable -notmatch '^[a-fA-F0-9]{64}$') -or
            ($state.fp32 -and $state.fp32 -notmatch '^[a-fA-F0-9]{64}$') -or
            ($state.int8 -and $state.int8 -notmatch '^[a-fA-F0-9]{64}$')) {
            throw "Unrecognized runtime ownership marker $ownerPath."
        }
    } else {
        $state = [pscustomobject]@{ owner = $ownerName; schema = 1; executable = ''; previous_executable = ''; fp32 = ''; int8 = '' }
    }
    foreach ($precision in @('fp32', 'int8')) {
        $previous = "previous_$precision"
        if (-not $state.PSObject.Properties[$previous]) {
            $state | Add-Member -NotePropertyName $previous -NotePropertyValue ''
        }
        if ($state.$previous -and $state.$previous -notmatch '^[a-fA-F0-9]{64}$') {
            throw "Invalid previous configuration digest in $ownerPath."
        }
    }
    Assert-OwnedFile $exe $state.executable $state.previous_executable
    Assert-OwnedFile $canonicalConfig $state.fp32 $state.previous_fp32
    Assert-OwnedFile $alternateConfig $state.int8 $state.previous_int8
    return $state
}

function Write-OwnedRuntime($State) {
    $staged = "$ownerPath.$([Guid]::NewGuid().ToString('N')).partial"
    try {
        [IO.File]::WriteAllText($staged, ($State | ConvertTo-Json), [Text.Encoding]::ASCII)
        if (Test-Path -LiteralPath $ownerPath) {
            [IO.File]::Replace($staged, $ownerPath, [NullString]::Value)
        } else {
            [IO.File]::Move($staged, $ownerPath)
        }
    } finally {
        if (Test-Path -LiteralPath $staged) { Remove-Item -LiteralPath $staged }
    }
}

# Refuse conflicts before invoking downloads or the compiler.
$null = Read-OwnedRuntime
foreach ($directory in @($downloads, $models, $toolchain, $bin)) {
    [IO.Directory]::CreateDirectory($directory) | Out-Null
}

function Get-PinnedAsset([string]$Url, [string]$Sha256, [long]$Size, [string]$Name = (Split-Path -Leaf $Url)) {
    $name = $Name
    $target = Join-Path $downloads $name
    if (-not (Test-Path -LiteralPath $target)) {
        $temporary = "$target.$([Guid]::NewGuid().ToString('N')).partial"
        try {
            Write-Host "Downloading pinned artifact $name"
            $transferLimit = if ($Size -le 5MB) { 30 } else { 15 }
            & curl.exe -4 --fail --location --silent --show-error --connect-timeout 8 --max-time $transferLimit --output $temporary $Url
            if ($LASTEXITCODE -ne 0 -or (Get-Item -LiteralPath $temporary).Length -ne $Size) {
                if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary }
                Write-Host "Retrying $name as verified HTTP byte ranges"
                & $Go run (Join-Path $source 'fetch_asset.go') $Url $temporary ("$Size") $Sha256
                if ($LASTEXITCODE -ne 0) { throw "Range download failed for $name (go exit $LASTEXITCODE)." }
            }
            Assert-Hash $temporary $Sha256
            [IO.File]::Move($temporary, $target)
        } finally {
            if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary }
        }
    }
    Assert-Hash $target $Sha256
    return $target
}

function Expand-PinnedAsset([string]$Archive, [string]$Destination, [string]$DirectoryName) {
    $target = Join-Path $Destination $DirectoryName
    $stamp = Join-Path $target '.archive.sha256'
    $hash = (Get-FileHash -LiteralPath $Archive -Algorithm SHA256).Hash
    if (Test-Path -LiteralPath $target) {
        if ((Test-Path -LiteralPath $stamp) -and (Get-Content -LiteralPath $stamp -Raw).Trim() -eq $hash) {
            return
        }
        throw "Existing directory $target is not marked as extracted from the pinned archive."
    }
    $stage = Join-Path $Destination "$DirectoryName.$([Guid]::NewGuid().ToString('N')).partial"
    [IO.Directory]::CreateDirectory($stage) | Out-Null
    & tar.exe -xf $Archive -C $stage
    if ($LASTEXITCODE -ne 0) { throw "Extraction failed for $Archive. Partial files are in $stage." }
    $expanded = Join-Path $stage $DirectoryName
    Set-Content -LiteralPath (Join-Path $expanded '.archive.sha256') -Encoding Ascii -Value $hash
    [IO.Directory]::Move($expanded, $target)
    if ((Get-ChildItem -LiteralPath $stage -Force | Measure-Object).Count -eq 0) {
        Remove-Item -LiteralPath $stage
    }
}

$asrName = 'sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17'
$ttsName = if ($TtsPrecision -eq 'fp32') { 'kokoro-multi-lang-v1_1' } else { 'kokoro-int8-multi-lang-v1_1' }
$compilerName = 'llvm-mingw-20260407-ucrt-x86_64'
$sherpa = 'https://github.com/k2-fsa/sherpa-onnx/releases/download'
$vadHash = '9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6'
$vad = Get-PinnedAsset "$sherpa/asr-models/silero_vad.onnx" $vadHash 643854
$asr = Get-PinnedAsset "$sherpa/asr-models/$asrName.tar.bz2" '7d1efa2138a65b0b488df37f8b89e3d91a60676e416f515b952358d83dfd347e' 163002883
$tts = if ($TtsPrecision -eq 'fp32') {
    Get-PinnedAsset "$sherpa/tts-models/$ttsName.tar.bz2" 'b78e1ac42b852e839cceaafbe88f66806bf5860992d1d7b9a3f2ad1198427aed' 364855331
} else {
    Get-PinnedAsset "$sherpa/tts-models/$ttsName.tar.bz2" '259c9c8bc906d6078e4e0570421885dabb68b539c2f970fcbb890a58eeaf3e9c' 147052523
}
$compiler = Get-PinnedAsset "https://github.com/mstorsjo/llvm-mingw/releases/download/20260407/$compilerName.zip" '3fc6e54b5f1102089d4d37095ba49f7b24e22290da78178b514a86b3126c6d9e' 187115849

# Build through the Go module verifier even when the large module ZIP needed ranges.
$modulePath = 'github.com/k2-fsa/sherpa-onnx-go-windows/v2'
$moduleVersion = 'v2.0.3'
$proxyRoot = Join-Path $root 'goproxy'
$proxyDir = Join-Path $proxyRoot "$modulePath/@v"
[IO.Directory]::CreateDirectory($proxyDir) | Out-Null
$moduleArtifacts = @(
    @{ Suffix = 'zip'; Size = 25518847; Hash = '34d50d08800d8db109b2b28efed0af801ffea13743efe77279f9c006e0a9cf25' },
    @{ Suffix = 'info'; Size = 205; Hash = 'a7c3605362d22b46884b853fdf023786e1ff64c694d03e852f04564403cc7721' },
    @{ Suffix = 'mod'; Size = 60; Hash = '92cc6203f90ca99bab3590b9d4fddd8492ec83839a57349f7284149883336b00' }
)
foreach ($artifact in $moduleArtifacts) {
    $name = "$moduleVersion.$($artifact.Suffix)"
    $cached = Get-PinnedAsset "https://proxy.golang.org/$modulePath/@v/$name" $artifact.Hash $artifact.Size "sherpa-onnx-go-windows-$moduleVersion.$($artifact.Suffix)"
    $local = Join-Path $proxyDir $name
    if (-not (Test-Path -LiteralPath $local)) { [IO.File]::Copy($cached, $local) }
    Assert-Hash $local $artifact.Hash
}
$vadModel = Join-Path $models 'silero_vad.onnx'
if (-not (Test-Path -LiteralPath $vadModel)) { [IO.File]::Copy($vad, $vadModel) }
Assert-Hash $vadModel $vadHash
Expand-PinnedAsset $asr $models $asrName
Expand-PinnedAsset $tts $models $ttsName
Expand-PinnedAsset $compiler $toolchain $compilerName

$compilerBin = Join-Path $toolchain "$compilerName/bin"
$override = @{
    CGO_ENABLED = '1'
    GOOS = 'windows'
    GOARCH = 'amd64'
    CC = ('"{0}"' -f (Join-Path $compilerBin 'x86_64-w64-mingw32-clang.exe'))
    GOMODCACHE = (Join-Path $root 'gomodcache')
    GOPROXY = ([Uri]::new($proxyRoot).AbsoluteUri + ',' + (& $Go env GOPROXY))
}
$original = @{}
$stagedExe = Join-Path $bin "worker-$([Guid]::NewGuid().ToString('N')).exe"
$stagedConfig = Join-Path $root "worker-$([Guid]::NewGuid().ToString('N')).config.partial"
Push-Location $source
try {
    foreach ($name in $override.Keys) {
        $original[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
        [Environment]::SetEnvironmentVariable($name, $override[$name], 'Process')
    }
    $moduleInfo = & $Go mod download -json "$modulePath@$moduleVersion"
    if ($LASTEXITCODE -ne 0) { throw ($moduleInfo -join [Environment]::NewLine) }
    $module = ($moduleInfo | ConvertFrom-Json).Dir
    & $Go build -trimpath -mod=readonly -o $stagedExe .
    if ($LASTEXITCODE -ne 0) { throw 'Speech worker build failed.' }

    $runtime = Get-ChildItem -LiteralPath $module -Recurse -Filter 'sherpa-onnx-c-api.dll' |
        Where-Object { $_.DirectoryName -match '(x86_64|amd64|x64)' } | Select-Object -First 1
    if (-not $runtime) { throw 'No amd64 sherpa-onnx c-api DLL found in the pinned Go module.' }
    foreach ($dll in Get-ChildItem -LiteralPath $runtime.DirectoryName -Filter '*.dll') {
        $destination = Join-Path $bin $dll.Name
        $hash = (Get-FileHash -LiteralPath $dll.FullName -Algorithm SHA256).Hash
        if (-not (Test-Path -LiteralPath $destination)) {
            [IO.File]::Copy($dll.FullName, $destination)
        }
        Assert-Hash $destination $hash
    }
    $config = if ($TtsPrecision -eq 'int8') { $alternateConfig } else { $canonicalConfig }
    $publishLock = [IO.File]::Open((Join-Path $root '.prepare.lock'), [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
    try {
        $state = Read-OwnedRuntime
        $previousDigest = if (Test-Path -LiteralPath $exe) { (Get-FileHash -LiteralPath $exe).Hash } else { '' }
        $nextDigest = (Get-FileHash -LiteralPath $stagedExe).Hash
        $configExists = Test-Path -LiteralPath $config
        $previousConfigDigest = if ($configExists) { (Get-FileHash -LiteralPath $config).Hash } else { '' }
        $previousConfigKey = "previous_$TtsPrecision"
        if (-not $configExists -or $Speaker -ge 0) {
            $template = if ($configExists) { Get-Content -LiteralPath $config -Raw } else { Get-Content -LiteralPath (Join-Path $source 'config.example.json') -Raw }
            if (-not $configExists -and $TtsPrecision -eq 'int8') {
                $template = $template.Replace('kokoro-multi-lang-v1_1', $ttsName).Replace("$ttsName/model.onnx", "$ttsName/model.int8.onnx")
                $alternate = $template | ConvertFrom-Json
                $alternate.threads = 4
                $template = $alternate | ConvertTo-Json -Depth 8
            }
            if ($Speaker -ge 0) {
                $voiceSettings = $template | ConvertFrom-Json
                $voiceSettings.speaker = $Speaker
                $template = $voiceSettings | ConvertTo-Json -Depth 8
            }
            [IO.File]::WriteAllText($stagedConfig, $template, [Text.Encoding]::ASCII)
            $state.$previousConfigKey = $previousConfigDigest
            $state.$TtsPrecision = (Get-FileHash -LiteralPath $stagedConfig).Hash
        }
        # Both exact executable digests are accepted if interrupted after this write.
        $state.executable = $nextDigest
        $state.previous_executable = $previousDigest
        Write-OwnedRuntime $state
        if (Test-Path -LiteralPath $stagedConfig) {
            if ($configExists) {
                Assert-OwnedFile $config $previousConfigDigest
                [IO.File]::Replace($stagedConfig, $config, [NullString]::Value)
            } else {
                [IO.File]::Move($stagedConfig, $config)
            }
        }
        if (-not $previousDigest) {
            [IO.File]::Move($stagedExe, $exe)
        } elseif ($previousDigest -ne $nextDigest) {
            Assert-Hash $exe $previousDigest
            [IO.File]::Replace($stagedExe, $exe, [NullString]::Value)
        }
        $state.previous_executable = ''
        $state.$previousConfigKey = ''
        Write-OwnedRuntime $state
    } finally {
        $publishLock.Dispose()
    }
    [pscustomobject]@{ Worker = $exe; Config = $config; SHA256 = $nextDigest }
} finally {
    foreach ($temp in @($stagedExe, $stagedConfig)) {
        if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp }
    }
    foreach ($name in $original.Keys) {
        [Environment]::SetEnvironmentVariable($name, $original[$name], 'Process')
    }
    Pop-Location
}
