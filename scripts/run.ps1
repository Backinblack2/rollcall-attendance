param([switch]$Lan, [string]$Certificate, [string]$Key, [switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$python = Join-Path (Get-Location) '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Run setup.bat once, then start the app with run.bat.' }
$serverArgs = @('-m','app.run')
if ($Lan) {
    if (-not $Certificate -or -not $Key) { throw 'LAN mode requires -Certificate and -Key for trusted HTTPS.' }
    if (-not (Test-Path -LiteralPath $Certificate) -or -not (Test-Path -LiteralPath $Key)) { throw 'Certificate/key files not found.' }
    $serverArgs += @('--lan','--cert',$Certificate,'--key',$Key)
}
if ($NoBrowser) { $serverArgs += '--no-browser' }
& $python @serverArgs
exit $LASTEXITCODE
