param([switch]$NoOpen, [switch]$MeetingOnly)
$ErrorActionPreference = 'Stop'
$adb = Join-Path $env:LOCALAPPDATA 'Android\Sdk\platform-tools\adb.exe'
$serial = '1f25a7cf58fbe098'

function Invoke-Adb {
    param([string[]]$Arguments)
    $result = & $adb -s $serial @Arguments 2>&1
    if ($LASTEXITCODE -ne 0) { throw ($result -join "`n") }
    return ($result -join "`n")
}

function Wait-Page {
    param([string]$Url, [int]$TimeoutSeconds = 180, [switch]$Model)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    do {
        try {
            $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3
            if ($response.StatusCode -eq 200) {
                if (-not $Model -or (($response.Content | ConvertFrom-Json).status -eq 'ready')) { return }
            }
        } catch {}
        Start-Sleep -Seconds 2
    } while ((Get-Date) -lt $deadline)
    throw "Service did not become ready: $Url. Run this launcher again after the box finishes booting."
}

try {
    if (-not (Test-Path -LiteralPath $adb)) { throw "ADB was not found: $adb" }
    Write-Host '[1/4] Waiting for the RK3588 USB connection (up to 120 seconds)...'
    $deadline = (Get-Date).AddSeconds(120)
    $connected = $false
    do {
        try {
            $state = & $adb -s $serial get-state 2>$null
            if ($LASTEXITCODE -eq 0 -and $state -eq 'device') { $connected = $true; break }
        } catch {}
        Start-Sleep -Seconds 2
    } while ((Get-Date) -lt $deadline)
    if (-not $connected) { throw 'Box not connected. Check its power and USB data cable, then retry.' }

    Write-Host '[2/4] Starting remote desktop and Qwen NPU services...'
    Invoke-Adb -Arguments @('shell', 'systemctl start rk3588-x11vnc.service rk3588-novnc.service docker.service rk3588-public-sshd.service rk3588-public-tunnel.service') | Out-Null
    Invoke-Adb -Arguments @('shell', 'docker start rk3588-meeting') | Out-Null
    Invoke-Adb -Arguments @('forward', 'tcp:6080', 'tcp:6080') | Out-Null
    Invoke-Adb -Arguments @('forward', 'tcp:8088', 'tcp:8080') | Out-Null
    Invoke-Adb -Arguments @('forward', 'tcp:8090', 'tcp:8090') | Out-Null

    Write-Host '[3/4] Waiting for the desktop and model to become ready...'
    Wait-Page -Url 'http://127.0.0.1:6080/vnc.html'
    Wait-Page -Url 'http://127.0.0.1:8088/health' -Model
    Wait-Page -Url 'http://127.0.0.1:8090/health' -Model
    $services = Invoke-Adb -Arguments @('shell', 'systemctl is-active rk3588-x11vnc.service rk3588-novnc.service docker.service rk3588-public-sshd.service rk3588-public-tunnel.service')
    Write-Host $services

    Write-Host '[4/4] Ready.'
    Write-Host 'Desktop: http://127.0.0.1:6080/vnc.html'
    Write-Host 'Chat:    http://127.0.0.1:8088/'
    Write-Host 'Meeting: http://127.0.0.1:8090/'
    Write-Host 'Public:  https://47.104.9.105/ (box must have Internet)'
    if (-not $NoOpen) {
        if (-not $MeetingOnly) {
        Start-Process 'http://127.0.0.1:6080/vnc.html?autoconnect=true&resize=scale&reconnect=true&reconnect_delay=2000'
        Start-Process 'http://127.0.0.1:8088/'
        }
        Start-Process 'http://127.0.0.1:8090/'
    }
    exit 0
} catch {
    Write-Host "FAILED: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
