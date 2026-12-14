param([ValidateSet('download','upload')][string]$Action='download', [string]$ModelId='all', [string]$Manifest='', [ValidateRange(1,32)][int]$Concurrency=12, [string]$CdnAddress='')
$ErrorActionPreference='Stop'
if($Manifest) {$manifestPath=(Resolve-Path -LiteralPath $Manifest).Path;$root=Split-Path -Parent $manifestPath}
else {$root=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../downloads/model-comparison-20261204'));$manifestPath=Join-Path $root 'manifest.json'}
$models=Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
if($ModelId -ne 'all') {$models=@($models | Where-Object id -eq $ModelId)}
$chunk=16777216L
$proxyUrl=[Net.Http.HttpClient]::DefaultProxy.GetProxy([uri]'https://huggingface.co').AbsoluteUri
foreach($model in $models) {
    if([IO.Path]::GetFileName($model.filename) -ne $model.filename -or $model.id -notmatch '^[a-z0-9]+$') {throw 'Unsafe model filename or id'}
    $dest=Join-Path $root $model.filename
    $size=[long]$model.size
    $count=[int][Math]::Ceiling($size/$chunk)
    $parts=Join-Path $root ($model.id+'-'+$Action+'-parts')
    if($Action -eq 'download' -and (Test-Path $dest) -and (Get-Item $dest).Length -eq $size) {
        if((Get-FileHash $dest -Algorithm SHA256).Hash.ToLowerInvariant() -eq $model.sha256) {
            Write-Output ('Already verified '+$model.id)
            continue
        }
    }
    New-Item -ItemType Directory -Force $parts | Out-Null
    $id=$model.id
    if($Action -eq 'download') {
        $url='https://huggingface.co/'+$model.repo+'/resolve/'+$model.revision+'/'+$model.remote_file
        0..($count-1) | ForEach-Object -ThrottleLimit $Concurrency -Parallel {
            $ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'
            $i=$_; $start=$i*$using:chunk; $end=[Math]::Min($using:size-1,$start+$using:chunk-1)
            $expected=$end-$start+1
            $part=Join-Path $using:parts ('{0:D4}.part' -f $i)
            if((Test-Path $part) -and (Get-Item $part).Length -eq $expected) { return }
            for($attempt=0;$attempt -lt 4;$attempt++) {
                try {
                    $headers=$part+'.headers'
                    $info=[Diagnostics.ProcessStartInfo]::new('curl.exe')
                    $info.UseShellExecute=$false;$info.RedirectStandardError=$true
                    foreach($arg in @('--proxy',$using:proxyUrl,'--noproxy','us.aws.cdn.hf.co,cdn-lfs-us-1.hf.co','--http1.1','-sSfL','--connect-timeout','10','--max-time','90','--range',"$start-$end",'-D',$headers,'-o',$part,($using:url+'?download=true&part='+$i+'&attempt='+$attempt))) {$info.ArgumentList.Add([string]$arg)}
                    if($using:CdnAddress) {$info.ArgumentList.Add('--resolve');$info.ArgumentList.Add('us.aws.cdn.hf.co:443:'+$using:CdnAddress)}
                    $process=[Diagnostics.Process]::Start($info)
                    $errorText=$process.StandardError.ReadToEnd();$process.WaitForExit()
                    if($process.ExitCode -ne 0){throw ('Download connection failed: '+$errorText)}
                    if((Get-Item $part).Length -ne $expected -or (Get-Content $headers -Raw) -notmatch "content-range:\s*bytes $start-$end/") { throw 'Incorrect range or size' }
                    Remove-Item -LiteralPath $headers -Force
                    if($i%10 -eq 0) {Write-Output ("Downloaded $using:id chunk $i")}
                    return
                } catch {if($attempt -eq 3){throw};Start-Sleep -Seconds 1}
            }
        }
        $out=[IO.File]::Create($dest)
        try {
            for($i=0;$i -lt $count;$i++) {
                $part=Join-Path $parts ('{0:D4}.part' -f $i)
                if((Get-Item $part).Length -ne [Math]::Min($chunk,$size-$i*$chunk)){throw "Missing part $i"}
                $inputFile=[IO.File]::OpenRead($part)
                try {$inputFile.CopyTo($out)} finally {$inputFile.Dispose()}
            }
        } finally {$out.Dispose()}
    } else {
        if((Get-FileHash $dest -Algorithm SHA256).Hash.ToLowerInvariant() -ne $model.sha256) {throw 'Source checksum mismatch'}
        $inputFile=[IO.File]::OpenRead($dest);$buffer=[byte[]]::new($chunk)
        try {
            for($i=0;$i -lt $count;$i++) {
                $len=[int][Math]::Min($chunk,$size-$i*$chunk);$read=0
                while($read -lt $len) {$n=$inputFile.Read($buffer,$read,$len-$read);if(!$n){throw 'Unexpected EOF'};$read+=$n}
                $out=[IO.File]::Create((Join-Path $parts ('{0:D4}.part' -f $i)))
                try {$out.Write($buffer,0,$len)} finally {$out.Dispose()}
            }
        } finally {$inputFile.Dispose()}
        0..($count-1) | ForEach-Object -ThrottleLimit $Concurrency -Parallel {
            $ErrorActionPreference='Stop';$ProgressPreference='SilentlyContinue';$i=$_
            $part=Join-Path $using:parts ('{0:D4}.part' -f $i)
            for($attempt=0;$attempt -lt 4;$attempt++) {
                try {
                    Invoke-WebRequest -Uri ('http://127.0.0.1:8895/'+$using:id+'/'+$i) -Method Put -InFile $part -TimeoutSec 180 | Out-Null
                    if($i%10 -eq 0){Write-Output ("Uploaded $using:id chunk $i")}
                    return
                } catch {if($attempt -eq 3){throw};Start-Sleep -Seconds 1}
            }
        }
    }
    if((Get-FileHash $dest -Algorithm SHA256).Hash.ToLowerInvariant() -ne $model.sha256){throw 'Checksum mismatch'}
    Write-Output ('VERIFIED '+$id)
    $resolved=(Resolve-Path $parts).Path
    if($resolved -ne (Join-Path $root ($id+'-'+$Action+'-parts'))){throw 'Unexpected temporary path'}
    Remove-Item -LiteralPath $resolved -Recurse -Force
}
