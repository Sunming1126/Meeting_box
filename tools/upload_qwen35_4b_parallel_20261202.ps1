$ErrorActionPreference = 'Stop'
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../downloads/qwen35-4b'))
$parts = Join-Path $root 'usb-parts'
New-Item -ItemType Directory -Force $parts | Out-Null
$size, $chunk = 5578247044L, 16777216L
$count = [int][Math]::Ceiling($size / $chunk)
$source = [IO.File]::OpenRead((Join-Path $root 'qwen3.5-4b_w8a8_rk3588.rkllm'))
$buffer = [byte[]]::new($chunk)
try {
    for ($index=0; $index -lt $count; $index++) {
        $length = [int][Math]::Min($chunk, $size-$index*$chunk)
        $read = 0
        while ($read -lt $length) {
            $n = $source.Read($buffer, $read, $length-$read)
            if ($n -eq 0) { throw 'Unexpected EOF' }
            $read += $n
        }
        $dest = [IO.File]::Create((Join-Path $parts ('{0:D4}.part' -f $index)))
        try { $dest.Write($buffer,0,$length) } finally { $dest.Dispose() }
    }
} finally { $source.Dispose() }
Write-Output 'USB chunks prepared'
$watch = [Diagnostics.Stopwatch]::StartNew()
0..($count-1) | ForEach-Object -ThrottleLimit 12 -Parallel {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    $index = $_
    $path = Join-Path $using:parts ('{0:D4}.part' -f $index)
    for ($attempt=0; $attempt -lt 4; $attempt++) {
        try {
            Invoke-WebRequest -Uri ('http://127.0.0.1:8895/model4b/'+$index) -Method Put -InFile $path -TimeoutSec 180 | Out-Null
            if ($index % 20 -eq 0) { Write-Output "Transferred chunk $index" }
            return
        } catch { if ($attempt -eq 3) { throw }; Start-Sleep -Seconds 1 }
    }
}
'UPLOAD DONE in {0:N1} seconds' -f $watch.Elapsed.TotalSeconds
