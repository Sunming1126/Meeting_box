$ErrorActionPreference = 'Stop'
$root = Join-Path $PSScriptRoot '../downloads/qwen35-4b'
$root = [IO.Path]::GetFullPath($root)
$parts = Join-Path $root 'parts'
New-Item -ItemType Directory -Force $parts | Out-Null
$size = 5578247044L
$chunk = 16777216L
$count = [int][Math]::Ceiling($size / $chunk)
$url = 'https://huggingface.co/t-firefly/qwen3.5-4b-rkllm-rk3588/resolve/7b237b3c788f882141f3eaf1c357704bc5c451c5/qwen3.5-4b_w8a8_rk3588.rkllm'
0..($count-1) | ForEach-Object -ThrottleLimit 12 -Parallel {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    $index = $_
    $start = $index * $using:chunk
    $end = [Math]::Min($using:size-1, $start + $using:chunk-1)
    $expected = $end-$start+1
    $file = Join-Path $using:parts ('{0:D4}.part' -f $index)
    if ((Test-Path $file) -and (Get-Item $file).Length -eq $expected) { return }
    for ($attempt=0; $attempt -lt 4; $attempt++) {
        try {
            $r = Invoke-WebRequest -Uri ($using:url + '?download=true&chunk=' + $index) -Headers @{Range="bytes=$start-$end"} -OutFile $file -PassThru -TimeoutSec 120
            if ((Get-Item $file).Length -ne $expected) { throw 'Incorrect chunk size' }
            if ($r.Headers.'Content-Range' -notmatch "bytes $start-$end/") { throw 'Incorrect content range' }
            Write-Output "Completed chunk $index"
            return
        } catch { if ($attempt -eq 3) { throw }; Start-Sleep -Seconds 2 }
    }
}
$dest = Join-Path $root 'qwen3.5-4b_w8a8_rk3588.rkllm'
$stream = [IO.File]::Create($dest)
try {
    for ($index=0; $index -lt $count; $index++) {
        $file = Join-Path $parts ('{0:D4}.part' -f $index)
        $expected = [Math]::Min($chunk, $size-$index*$chunk)
        if ((Get-Item $file).Length -ne $expected) { throw "Missing chunk $index" }
        $inputStream = [IO.File]::OpenRead($file)
        try { $inputStream.CopyTo($stream) } finally { $inputStream.Dispose() }
    }
} finally { $stream.Dispose() }
$hash = (Get-FileHash $dest -Algorithm SHA256).Hash.ToLowerInvariant()
if ($hash -ne 'b85fa61156f5e3019291acffa4039644cb56048c86b35b99cbd32d3253203968') { throw "SHA256 mismatch: $hash" }
Write-Output "VERIFIED $hash"
