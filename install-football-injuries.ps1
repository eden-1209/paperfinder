# European Football Injuries (2020-2025) filter installer for Windows PowerShell (5.1 and 7+).
# Runs in strict order:
#   1. Bootstrap runtime prerequisites (uv + Python 3.12, or winget/system Python + venv + pip).
#   2. Install EVERY tool requirement first (numpy, pandas, kagglehub) and verify imports.
#   3. Only after requirements succeed, install the `football-injuries` CLI and smoke-test it.
#   4. Launch `football-injuries` immediately.

param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$ToolArgs
)

& {
    $ErrorActionPreference = 'Stop'
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    } catch {
        # Ignore on PowerShell 7+ / platforms where TLS 1.2+ is already default.
    }

    $ArchiveUrl = if ($env:FOOTBALL_INJURIES_ARCHIVE_URL) { $env:FOOTBALL_INJURIES_ARCHIVE_URL } else { 'https://github.com/eden-1209/paperfinder/archive/refs/heads/feat/kaggle-football-injury-filter.zip' }
    $PyTarget = if ($env:FOOTBALL_INJURIES_PYTHON) { $env:FOOTBALL_INJURIES_PYTHON } else { '3.12' }
    $LocalBin = Join-Path $env:USERPROFILE '.local\bin'
    $CargoBin = Join-Path $env:USERPROFILE '.cargo\bin'
    $VenvDir = if ($env:FOOTBALL_INJURIES_VENV_DIR) { $env:FOOTBALL_INJURIES_VENV_DIR } else { Join-Path $env:LOCALAPPDATA 'football-injuries\venv' }
    $Requirements = @('numpy', 'pandas', 'kagglehub')

    function Refresh-Path {
        $machinePath = [Environment]::GetEnvironmentVariable('Path', 'Machine')
        $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
        $parts = @($LocalBin, $CargoBin)
        if ($userPath) { $parts += ($userPath -split ';') }
        if ($machinePath) { $parts += ($machinePath -split ';') }
        if ($env:Path) { $parts += ($env:Path -split ';') }
        $seen = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
        $merged = foreach ($p in $parts) {
            if ($p -and $seen.Add($p.TrimEnd('\'))) { $p }
        }
        $env:Path = ($merged -join ';')
    }

    function Ensure-UserPathEntry([string]$Entry) {
        $current = [Environment]::GetEnvironmentVariable('Path', 'User')
        $items = @()
        if ($current) { $items = $current -split ';' | Where-Object { $_ -ne '' } }
        $exists = $items | Where-Object { $_.TrimEnd('\') -ieq $Entry.TrimEnd('\') }
        if (-not $exists) {
            $newPath = (($items + $Entry) -join ';')
            [Environment]::SetEnvironmentVariable('Path', $newPath, 'User')
            Write-Host "  Added $Entry to your User PATH."
        }
        Refresh-Path
    }

    function Test-PythonOk([string]$Exe, [string[]]$PrefixArgs = @()) {
        try {
            & $Exe @PrefixArgs -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" *> $null
            return ($LASTEXITCODE -eq 0)
        } catch {
            return $false
        }
    }

    function Find-Python {
        $candidates = @(
            @{ Exe = 'py'; Args = @('-3.13') },
            @{ Exe = 'py'; Args = @('-3.12') },
            @{ Exe = 'py'; Args = @('-3.11') },
            @{ Exe = 'py'; Args = @('-3.10') },
            @{ Exe = 'py'; Args = @('-3') },
            @{ Exe = 'python3'; Args = @() },
            @{ Exe = 'python'; Args = @() }
        )
        foreach ($c in $candidates) {
            if (Get-Command $c.Exe -ErrorAction SilentlyContinue) {
                if (Test-PythonOk $c.Exe $c.Args) {
                    return $c
                }
            }
        }
        return $null
    }

    function Install-Uv {
        Refresh-Path
        if (Get-Command 'uv' -ErrorAction SilentlyContinue) {
            return $true
        }
        Write-Host '  Installing uv (manages standalone Python and environments without admin rights)...'
        try {
            Invoke-RestMethod 'https://astral.sh/uv/install.ps1' | Invoke-Expression
            Refresh-Path
            return [bool](Get-Command 'uv' -ErrorAction SilentlyContinue)
        } catch {
            Write-Warning "Could not install uv: $($_.Exception.Message)"
            return $false
        }
    }

    function Verify-Requirements([string]$Vpy) {
        & $Vpy -c "import numpy, pandas, kagglehub; print(f'  Verified requirements: numpy {numpy.__version__}, pandas {pandas.__version__}, kagglehub {kagglehub.__version__}')"
        if ($LASTEXITCODE -ne 0) {
            throw 'Requirement verification failed (numpy, pandas, kagglehub).'
        }
    }

    function Setup-WithUv {
        Write-Host "[1/4] Checking runtime prerequisites (uv + Python $PyTarget)..."
        if (-not (Install-Uv)) { return $false }

        Write-Host "[2/4] Creating isolated environment and installing ALL requirements first ($($Requirements -join ' '))..."
        $venvParent = Split-Path -Parent $VenvDir
        New-Item -ItemType Directory -Force -Path $venvParent | Out-Null
        & uv venv --clear --python $PyTarget $VenvDir
        if ($LASTEXITCODE -ne 0) { return $false }

        $vpy = Join-Path $VenvDir 'Scripts\python.exe'
        & uv pip install --python $vpy --upgrade @Requirements
        if ($LASTEXITCODE -ne 0) { return $false }
        Verify-Requirements $vpy

        Write-Host '[3/4] Installing football-injuries CLI (requirements already satisfied)...'
        & uv pip install --python $vpy --no-deps --force-reinstall "paperfinder @ $ArchiveUrl"
        if ($LASTEXITCODE -ne 0) { return $false }
        Ensure-UserPathEntry (Join-Path $VenvDir 'Scripts')
        return $true
    }

    function Setup-WithVenvPip {
        Write-Host '[1/4] Falling back to system Python >= 3.10 + venv + pip...'
        $py = Find-Python
        if (-not $py) {
            if (Get-Command 'winget' -ErrorAction SilentlyContinue) {
                Write-Host '  Installing Python 3.12 via winget...'
                & winget install --id Python.Python.3.12 --exact --silent --accept-package-agreements --accept-source-agreements
                Refresh-Path
                $py = Find-Python
            }
        }
        if (-not $py) {
            throw 'Could not find or install Python 3.10+. Install Python 3.12 from https://www.python.org/downloads/ (check "Add python.exe to PATH") and re-run.'
        }

        $venvParent = Split-Path -Parent $VenvDir
        New-Item -ItemType Directory -Force -Path $venvParent | Out-Null

        Write-Host "  Creating isolated virtual environment at $VenvDir..."
        $exe = $py.Exe
        $pyArgs = $py.Args
        & $exe @pyArgs -m venv $VenvDir
        if ($LASTEXITCODE -ne 0) { throw 'Failed to create virtual environment.' }

        $vpy = Join-Path $VenvDir 'Scripts\python.exe'
        & $vpy -m pip --version *> $null
        if ($LASTEXITCODE -ne 0) {
            Write-Host '  Bootstrapping pip via ensurepip...'
            & $vpy -m ensurepip --upgrade
            if ($LASTEXITCODE -ne 0) { throw 'Failed to bootstrap pip with ensurepip.' }
        }

        Write-Host "[2/4] Installing ALL requirements first ($($Requirements -join ' '))..."
        & $vpy -m pip install --upgrade pip
        if ($LASTEXITCODE -ne 0) { throw 'Failed to upgrade pip.' }
        & $vpy -m pip install --upgrade @Requirements
        if ($LASTEXITCODE -ne 0) { throw 'Failed to install required packages.' }
        Verify-Requirements $vpy

        Write-Host '[3/4] Installing football-injuries CLI (requirements already satisfied)...'
        & $vpy -m pip install --no-deps --force-reinstall "paperfinder @ $ArchiveUrl"
        if ($LASTEXITCODE -ne 0) { throw 'Failed to install football-injuries CLI.' }
        Ensure-UserPathEntry (Join-Path $VenvDir 'Scripts')
    }

    Write-Host '=== European Football Injuries Filter Installer ==='
    Refresh-Path

    $ok = $false
    try {
        $ok = Setup-WithUv
    } catch {
        Write-Warning "uv setup did not complete: $($_.Exception.Message)"
        $ok = $false
    }
    if (-not $ok) {
        Write-Host '  Switching to Python venv + pip fallback...'
        Setup-WithVenvPip
    }

    $cmd = Join-Path $VenvDir 'Scripts\football-injuries.exe'
    if (-not (Test-Path $cmd)) {
        throw "Installation finished, but executable was not found at $cmd."
    }

    & $cmd --help *> $null
    if ($LASTEXITCODE -ne 0) {
        throw "Smoke test failed: $cmd --help"
    }

    Write-Host ''
    Write-Host 'Installed football-injuries successfully!'
    Write-Host "  Binary: $cmd"
    Write-Host '  Re-run anytime: football-injuries'

    if ($env:FOOTBALL_INJURIES_NO_LAUNCH -eq '1') {
        Write-Host '[4/4] Skipping launch (FOOTBALL_INJURIES_NO_LAUNCH=1).'
        return
    }

    Write-Host ''
    Write-Host '[4/4] Launching football-injuries...'
    if ($ToolArgs) {
        & $cmd @ToolArgs
    } else {
        & $cmd
    }
}
