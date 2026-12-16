$ErrorActionPreference = 'Stop'
$exe = (Resolve-Path 'build/smoke/MirrorFlow/MirrorFlow.exe').Path
$env:Path = "$env:SystemRoot\System32;$env:SystemRoot"
$process = Start-Process -FilePath $exe -WorkingDirectory (Split-Path $exe) -WindowStyle Hidden -PassThru
for ($i = 0; $i -lt 120; $i++) {
    Start-Sleep -Milliseconds 500
    if ($process.HasExited) { throw 'Early exit during offline launch' }
    $app = Get-Process -Name MirrorFlow -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -eq $exe -and $_.MainWindowTitle -match '安卓投屏|MirrorFlow . Android' } |
        Select-Object -First 1
    if ($app -and $app.Responding) { break }
}
if (!$app -or !$app.Responding -or !$app.CloseMainWindow()) { throw 'No responding editor' }
if (!$process.WaitForExit(15000) -or $process.ExitCode -ne 0) { throw 'Failed to close editor' }
