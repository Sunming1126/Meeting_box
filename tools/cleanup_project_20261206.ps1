$ErrorActionPreference = 'Stop'
$workspace = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$auditDirectory = Join-Path $workspace 'tests/cleanup/20261206'
New-Item -ItemType Directory -Force -Path $auditDirectory | Out-Null
$relativeTargets = @(
    'apps/meeting_mobile/build',
    'apps/meeting_mobile/.dart_tool',
    'apps/meeting_mobile/android/.gradle',
    '.tools/dotnet10', '.tools/nuget', '.tools/jdk21', '.tools/dotnet-home',
    'releases/rk3588-meeting-models.tar',
    'releases/rk3588-meeting-image.tar.gz',
    'releases/friend_20261127',
    'releases/friend_nomodel_20261127',
    'downloads/research/huiyi-20261205/dotnet-sdk-10.0.404-win-x64.zip',
    'downloads/research/huiyi-20261205/microsoft-jdk-21-windows-x64.zip',
    'downloads/research/huiyi-20261205/HuiYi-Android-x64.apk',
    'downloads/research/huiyi-20261205/source.tar.gz',
    'tests/mobile/emulator/RK3588_Meeting_QA.avd/snapshots'
)
$retainedVersions = @(Get-ChildItem -LiteralPath (Join-Path $workspace 'releases/mobile') -Directory | Where-Object { $_.Name -match '^v[0-9]+\.[0-9]+\.[0-9]+$' } | Sort-Object { [version]$_.Name.Substring(1) } -Descending | Select-Object -First 2 -ExpandProperty Name)
foreach ($apk in Get-ChildItem -LiteralPath (Join-Path $workspace 'releases/mobile') -Recurse -File -Filter '*.apk') {
    $retain = $apk.Directory.Name -in $retainedVersions -and $apk.Name.EndsWith('-arm64.apk')
    if (-not $retain) { $relativeTargets += [IO.Path]::GetRelativePath($workspace, $apk.FullName) }
}
# Only generated .NET output directories; source, model and recording folders are excluded.
foreach ($base in @('third_party/huiyi/src', 'third_party/huiyi/tests', 'third_party/huiyi/tools')) {
    $directory = Join-Path $workspace $base
    foreach ($item in Get-ChildItem -LiteralPath $directory -Directory -Recurse -Force) {
        if ($item.Name -in @('bin', 'obj')) { $relativeTargets += [IO.Path]::GetRelativePath($workspace, $item.FullName) }
    }
}
$plan = @()
$coveredTargets = @()
foreach ($relative in $relativeTargets | Select-Object -Unique | Sort-Object Length) {
    $normalized = $relative.Replace('/', '\').TrimEnd('\')
    if (-not ($coveredTargets | Where-Object { $normalized.StartsWith($_ + '\', [StringComparison]::OrdinalIgnoreCase) })) {
        $coveredTargets += $normalized
    }
}
foreach ($relative in $coveredTargets) {
    $candidate = Join-Path $workspace $relative
    if (-not (Test-Path -LiteralPath $candidate)) { continue }
    $resolved = (Resolve-Path -LiteralPath $candidate).Path
    if (-not $resolved.StartsWith($workspace + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
        throw "Target outside workspace: $resolved"
    }
    if ($resolved -eq $workspace -or $relative -match '(^|[\\/])\.secrets([\\/]|$)') { throw "Protected target: $resolved" }
    $entry = Get-Item -LiteralPath $resolved -Force
    if ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Reparse point rejected: $resolved" }
    $files = if ($entry.PSIsContainer) { @(Get-ChildItem -LiteralPath $resolved -Recurse -File -Force) } else { @($entry) }
    $bytes = [long](($files | Measure-Object -Property Length -Sum).Sum)
    $plan += [pscustomobject]@{path=$relative; absolutePath=$resolved; bytes=$bytes; files=$files.Count}
}
$plan | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $auditDirectory 'cleanup-plan.json') -Encoding utf8
$disk = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($workspace))
$freeBefore = $disk.AvailableFreeSpace
$removed = @(); $failures = @()
foreach ($entry in $plan) {
    try {
        # Targets were resolved and bounded above. Use PowerShell end-to-end for deletion.
        Remove-Item -LiteralPath $entry.absolutePath -Recurse -Force
        if (Test-Path -LiteralPath $entry.absolutePath) { throw 'Target remains after deletion' }
        $removed += $entry
    } catch {
        $failures += [pscustomobject]@{path=$entry.path; error=$_.Exception.Message}
    }
}
$report = [pscustomobject]@{
    date='2026-12-06'; removedTargets=$removed; failures=$failures
    removedLogicalBytes=[long](($removed | Measure-Object bytes -Sum).Sum)
    freeDiskBefore=$freeBefore; freeDiskAfter=$disk.AvailableFreeSpace
    retained='current and rollback ARM64 APKs; source; models; signing files; meeting data; active emulator; old emulator userdata'
}
$report | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $auditDirectory '清理记录.json') -Encoding utf8
[pscustomobject]@{
    removedTargets=$removed.Count
    removedGiB=[math]::Round($report.removedLogicalBytes/1GB, 3)
    diskFreeIncreaseGiB=[math]::Round(($report.freeDiskAfter-$freeBefore)/1GB, 3)
    diskFreeGiB=[math]::Round($report.freeDiskAfter/1GB, 3)
    failures=$failures
} | ConvertTo-Json -Depth 5
if ($failures.Count -gt 0) { exit 1 }
