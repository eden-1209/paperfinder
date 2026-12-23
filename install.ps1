# Paperfinder cross-platform installer for Windows PowerShell (5.1 and 7+).
# Bootstraps all prerequisites automatically (uv, standalone Python 3.12, pip
# fallback via ensurepip/winget if uv is unavailable, isolated environment, and
# user PATH setup), requiring no pre-installed pip, git, or admin rights for
# the default path.

& {
    $ErrorActionPreference = 'Stop'
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    } catch {
        # Ignore on PowerShell 7+ / platforms where TLS 1.2+ is already default.
    }

    $ArchiveUrl = if ($env:PAPERFINDER_ARCHIVE_URL) { $env:PAPERFINDER_ARCHIVE_URL } else { 'https://github.com/eden-1209/paperfinder/archive/refs/heads/main.zip' }
    $PyTarget = if ($env:PAPERFINDER_PYTHON) { $env:PAPERFINDER_PYTHON } else { '3.12' }
    $LocalBin = Join-Path $env:USERPROFILE '.local\bin'
    $CargoBin = Join-Path $env:USERPROFILE '.cargo\bin'
    $VenvDir = Join-Path $env:LOCALAPPDATA 'paperfinder\venv'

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
            Write-Host "Added $Entry to your User PATH."
        }
        Refresh-Path
    }

    function Test-PythonOk([string]$Exe, [string[]]$PrefixArgs = @()) {
        try {
            if ($Exe -like '*\Microsoft\WindowsApps\*') {
                return $false
            }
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
            @{ Exe = 'python'; Args = @() },
            @{ Exe = 'python3'; Args = @() }
        )
        foreach ($c in $candidates) {
            foreach ($cmdInfo in @(Get-Command $c.Exe -All -ErrorAction SilentlyContinue)) {
                if ($cmdInfo.Source -and ($cmdInfo.Source -notlike '*\Microsoft\WindowsApps\*')) {
                    if (Test-PythonOk $cmdInfo.Source $c.Args) {
                        return @{ Exe = $cmdInfo.Source; Args = $c.Args }
                    }
                }
            }
        }
        # Probe standard python.org per-user and system install locations directly.
        $roots = @($env:LOCALAPPDATA, $env:ProgramFiles, ${env:ProgramFiles(x86)}) | Where-Object { $_ }
        foreach ($root in $roots) {
            foreach ($ver in @('313', '312', '311', '310')) {
                $p = Join-Path $root "Programs\Python\Python$ver\python.exe"
                $p2 = Join-Path $root "Python$ver\python.exe"
                foreach ($cand in @($p, $p2)) {
                    if ((Test-Path $cand) -and (Test-PythonOk $cand @())) {
                        return @{ Exe = $cand; Args = @() }
                    }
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
        Write-Host 'Installing uv (manages Python and isolated environments without pip or admin rights)...'
        try {
            Invoke-RestMethod 'https://astral.sh/uv/install.ps1' | Invoke-Expression
            Refresh-Path
            return [bool](Get-Command 'uv' -ErrorAction SilentlyContinue)
        } catch {
            Write-Warning "Could not install uv: $($_.Exception.Message)"
            return $false
        }
    }

    function Install-WithUv {
        Write-Host "Installing Paperfinder and dependencies using uv (Python $PyTarget)..."
        & uv tool install --force --reinstall --python $PyTarget "paperfinder[embed] @ $ArchiveUrl"
        if ($LASTEXITCODE -eq 0) {
            try { & uv tool update-shell *> $null } catch { }
            Ensure-UserPathEntry $LocalBin
            return $true
        }
        Write-Warning 'Optional model2vec extra failed; installing base Paperfinder (uses built-in NumPy TF-IDF)...'
        & uv tool install --force --reinstall --python $PyTarget "paperfinder @ $ArchiveUrl"
        if ($LASTEXITCODE -eq 0) {
            try { & uv tool update-shell *> $null } catch { }
            Ensure-UserPathEntry $LocalBin
            return $true
        }
        return $false
    }

    function Install-WithVenvPip {
        Write-Host 'Falling back to isolated Python venv + pip...'
        $py = Find-Python
        if (-not $py) {
            if (Get-Command 'winget' -ErrorAction SilentlyContinue) {
                Write-Host 'Installing Python 3.12 via winget...'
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

        Write-Host "Creating isolated virtual environment at $VenvDir..."
        $exe = $py.Exe
        $pyArgs = $py.Args
        & $exe @pyArgs -m venv $VenvDir
        if ($LASTEXITCODE -ne 0) {
            throw 'Failed to create virtual environment.'
        }

        $vpy = Join-Path $VenvDir 'Scripts\python.exe'
        $scriptsDir = Join-Path $VenvDir 'Scripts'

        & $vpy -m pip --version *> $null
        if ($LASTEXITCODE -ne 0) {
            Write-Host 'Bootstrapping pip via ensurepip...'
            & $vpy -m ensurepip --upgrade
            if ($LASTEXITCODE -ne 0) { throw 'Failed to bootstrap pip with ensurepip.' }
        }

        & $vpy -m pip install --upgrade pip
        if ($LASTEXITCODE -ne 0) { throw 'Failed to upgrade pip.' }

        & $vpy -m pip install --upgrade "paperfinder[embed] @ $ArchiveUrl"
        if ($LASTEXITCODE -ne 0) {
            Write-Warning 'Optional model2vec extra failed; installing base Paperfinder (uses built-in NumPy TF-IDF)...'
            & $vpy -m pip install --upgrade "paperfinder @ $ArchiveUrl"
            if ($LASTEXITCODE -ne 0) { throw 'Failed to install Paperfinder.' }
        }

        Ensure-UserPathEntry $scriptsDir
    }

    Write-Host '=== Paperfinder Installer ==='
    Refresh-Path

    $installed = $false
    if (Install-Uv) {
        $installed = Install-WithUv
    }
    if (-not $installed) {
        Install-WithVenvPip
    }

    Refresh-Path
    $cmd = $null
    if ($env:UV_TOOL_BIN_DIR -and (Test-Path (Join-Path $env:UV_TOOL_BIN_DIR 'paperfinder.exe'))) {
        $cmd = Join-Path $env:UV_TOOL_BIN_DIR 'paperfinder.exe'
    } elseif (Test-Path (Join-Path $LocalBin 'paperfinder.exe')) {
        $cmd = Join-Path $LocalBin 'paperfinder.exe'
    } elseif (Get-Command 'paperfinder' -ErrorAction SilentlyContinue) {
        $cmd = (Get-Command 'paperfinder' -ErrorAction SilentlyContinue | Select-Object -First 1).Source
    } elseif (Test-Path (Join-Path $VenvDir 'Scripts\paperfinder.exe')) {
        $cmd = Join-Path $VenvDir 'Scripts\paperfinder.exe'
    }

    if (-not $cmd) {
        throw 'Paperfinder installed, but paperfinder.exe was not found. Restart PowerShell and check %USERPROFILE%\.local\bin.'
    }

    & $cmd --help *> $null
    if ($LASTEXITCODE -ne 0) {
        throw "Paperfinder smoke test failed: $cmd --help"
    }

    Write-Host ''
    Write-Host 'Paperfinder is installed!'
    Write-Host "  Binary: $cmd"
    Write-Host '  Run:    paperfinder'
    Write-Host ''
    Write-Host 'If your current PowerShell window says "paperfinder is not recognized", open a new PowerShell window.'
}
