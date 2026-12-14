$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
Push-Location (Join-Path $projectRoot 'apps/meeting_mobile')
try {
    & flutter build apk --release --target-platform android-arm64 --split-per-abi
    if ($LASTEXITCODE -ne 0) { throw 'ARM64 APK build failed' }
} finally {
    Pop-Location
}
