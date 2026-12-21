# Optional Windows x64 install. Resume from a .part only, never replace an existing installation.
param([string]$Tools = $env:JINGJIAN_TOOLS)
$ErrorActionPreference = 'Stop'
if (!$Tools) { $Tools = 'D:\DevelopmentTools\JingJian' }
$base = Join-Path $Tools 'Blender'
$name = 'blender-5.3.1-windows-x64'
$expected = '7545c1e6e505297e8ba63d2cd6939daeba6c90c91946a8f6b7ef741e334b8005'
$part = Join-Path $base "$name.zip.part"
$target = Join-Path $base $name
New-Item -ItemType Directory -Path $base -Force | Out-Null
if (Test-Path -LiteralPath $target) { throw "Existing folder: $target" }
if (!(Test-Path -LiteralPath $part) -or (Get-Item -LiteralPath $part).Length -lt 425321584) {
    curl.exe -fL --retry 3 --connect-timeout 20 --max-time 1800 -C - -o $part "https://download.blender.org/release/Blender5.3/$name.zip"
    if ($LASTEXITCODE) { throw "Download interrupted. Rerun to resume: $part" }
}
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $part).Hash -ne $expected) { throw "SHA256 mismatch: $part" }
tar.exe -xf $part -C $base
if ($LASTEXITCODE) { throw 'Extraction failed' }
& (Join-Path $target 'blender.exe') --version
if ($LASTEXITCODE) { throw 'Version check failed' }
Remove-Item -LiteralPath $part
