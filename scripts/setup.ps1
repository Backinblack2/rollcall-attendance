param([switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
$projectDirectory = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectDirectory
$setupDirectory = Join-Path $projectDirectory '.setup'
$environmentDirectory = Join-Path $projectDirectory '.venv'
$environmentPython = Join-Path $projectDirectory '.venv\Scripts\python.exe'
$logPath = Join-Path $setupDirectory 'setup.log'

function Test-Python311 {
    param([string]$Executable, [string[]]$PrefixArguments = @())
    if (-not $Executable) { return $false }
    try {
        $result = & $Executable @PrefixArguments -c "import sys,struct; print('READY' if sys.version_info[:2] == (3,11) and struct.calcsize('P') == 8 else 'OTHER')" 2>$null
        return ($LASTEXITCODE -eq 0 -and $result -eq 'READY')
    } catch { return $false }
}

function Invoke-SetupStep {
    param([string]$Executable, [string[]]$Arguments, [string]$FailureMessage)
    # Native tools can write normal progress messages to stderr in Windows PowerShell.
    $ErrorActionPreference = 'Continue'
    & $Executable @Arguments >> $logPath 2>&1
    $stepExitCode = $LASTEXITCODE
    if ($stepExitCode -ne 0) { throw $FailureMessage }
}

try {
    Write-Host ''
    Write-Host 'ROLLCALL - EASY SETUP' -ForegroundColor Cyan
    Write-Host 'Keep this window open. First setup needs internet and can take several minutes.'
    New-Item -ItemType Directory -Force -Path $setupDirectory | Out-Null
    Set-Content -LiteralPath $logPath -Value 'Rollcall setup' -Encoding UTF8

    Write-Host '[1/4] Checking Python...'
    if (Test-Path -LiteralPath $environmentDirectory) {
        if (Test-Python311 -Executable $environmentPython) {
            Write-Host '      Existing Python environment is ready.'
        } else {
            if ($CheckOnly) { throw 'The existing Python environment needs rebuilding. Run setup.bat without -CheckOnly.' }
            # A copied .venv can point to Python on the original PC. Move it aside
            # reversibly, after verifying both paths stay inside this project.
            $savedEnvironment = Join-Path $setupDirectory ('previous-environment-' + [Guid]::NewGuid().ToString('N'))
            $projectPrefix = [IO.Path]::GetFullPath($projectDirectory).TrimEnd('\') + '\'
            $sourcePath = [IO.Path]::GetFullPath($environmentDirectory)
            $destinationPath = [IO.Path]::GetFullPath($savedEnvironment)
            if (-not $sourcePath.StartsWith($projectPrefix, [StringComparison]::OrdinalIgnoreCase) -or
                -not $destinationPath.StartsWith($projectPrefix, [StringComparison]::OrdinalIgnoreCase)) {
                throw 'The app environment paths could not be verified. Setup stopped.'
            }
            Write-Host '      Preparing a fresh environment for this PC...'
            Move-Item -LiteralPath $sourcePath -Destination $destinationPath
        }
    }
    if (-not (Test-Path -LiteralPath $environmentPython)) {
        if ($CheckOnly) { throw 'Python environment is missing. Run setup.bat first.' }
        $runtimePython = $null
        $runtimeArguments = @()
        $candidates = @(
            (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe'),
            (Join-Path $env:ProgramFiles 'Python311\python.exe')
        )
        foreach ($candidate in $candidates) {
            if ((Test-Path -LiteralPath $candidate) -and (Test-Python311 -Executable $candidate)) {
                $runtimePython = $candidate
                break
            }
        }
        if (-not $runtimePython) {
            $launcher = Get-Command py.exe -ErrorAction SilentlyContinue
            if ($launcher -and (Test-Python311 -Executable $launcher.Source -PrefixArguments @('-3.11'))) {
                $runtimePython = $launcher.Source
                $runtimeArguments = @('-3.11')
            }
        }
        if (-not $runtimePython) {
            Write-Host '      Installing Python for your Windows account...'
            $installerPath = Join-Path $setupDirectory 'python-3.11.9-amd64.exe'
            if (-not (Test-Path -LiteralPath $installerPath)) {
                [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
                Invoke-WebRequest -UseBasicParsing -Uri 'https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe' -OutFile $installerPath
            }
            $signature = Get-AuthenticodeSignature -LiteralPath $installerPath
            if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'Python Software Foundation') {
                throw 'Python installer signature could not be verified. Setup stopped. See the setup log.'
            }
            $runtimeDirectory = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311'
            $installerArguments = @('/quiet','InstallAllUsers=0','PrependPath=0','Include_launcher=0','Include_test=0',('TargetDir="{0}"' -f $runtimeDirectory))
            $installer = Start-Process -FilePath $installerPath -ArgumentList $installerArguments -WindowStyle Hidden -Wait -PassThru
            if ($installer.ExitCode -notin @(0,3010)) { throw 'Python installation did not complete. See the setup log.' }
            $runtimePython = Join-Path $runtimeDirectory 'python.exe'
            if (-not (Test-Python311 -Executable $runtimePython)) { throw 'Python is not ready. Restart Windows, then run setup.bat again.' }
        }
        Invoke-SetupStep -Executable $runtimePython -Arguments ($runtimeArguments + @('-m','venv','.venv')) -FailureMessage 'Could not create the app environment.'
    }

    Write-Host '[2/4] Checking app packages...'
    & $environmentPython -m scripts.check_install >> $logPath 2>&1
    $packagesMissing = $LASTEXITCODE -ne 0
    if ($packagesMissing) {
        if ($CheckOnly) { throw 'App packages are missing. Run setup.bat first.' }
        Write-Host '      Downloading app packages. Please wait...'
        Invoke-SetupStep -Executable $environmentPython -Arguments @('-m','pip','install','--upgrade','pip') -FailureMessage 'Could not prepare the package installer. Check your internet connection.'
        Invoke-SetupStep -Executable $environmentPython -Arguments @('-m','pip','install','-r','requirements.txt') -FailureMessage 'Could not install app packages. Check your internet connection and the setup log.'
    } else { Write-Host '      Installed packages are ready; no download needed.' }
    Invoke-SetupStep -Executable $environmentPython -Arguments @('-m','pip','check') -FailureMessage 'Package compatibility check failed. See the setup log.'

    Write-Host '[3/4] Preparing the face model...'
    Write-Host '      The first run downloads model files. Later runs use the saved copy.'
    Invoke-SetupStep -Executable $environmentPython -Arguments @('-m','scripts.warmup') -FailureMessage 'The face model could not start. Check your internet connection and the setup log.'

    Write-Host '[4/4] Setup complete!' -ForegroundColor Green
    Write-Host ''
    Write-Host 'Next: double-click run.bat, or type .\run.bat'
    Write-Host 'The app opens in your browser. Its window shows your sign-in PIN.'
    exit 0
} catch {
    if (Test-Path -LiteralPath $setupDirectory) { Add-Content -LiteralPath $logPath -Value $_.Exception.Message }
    Write-Host ''
    Write-Host ('SETUP STOPPED: ' + $_.Exception.Message) -ForegroundColor Red
    Write-Host ('Details: ' + $logPath)
    Write-Host 'Share that log with the person helping you, then rerun setup.bat.'
    exit 1
}
