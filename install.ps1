# uncaged installer for Windows (PowerShell 5.1 or newer).
#
#   irm https://raw.githubusercontent.com/Mnilax/uncaged/main/install.ps1 | iex
#
# What it does (safe to run again):
#   1. Finds Python 3.9+. If there is none, installs uv from astral.sh and gets Python 3.12 with it.
#   2. Puts uncaged in %USERPROFILE%\.uncaged\app (git clone/pull, or the main branch zip without git).
#   3. Creates %USERPROFILE%\.uncaged\bin\uncaged.cmd and adds that folder to your user PATH.
#   4. Starts uncaged.
# It never asks for admin rights. Set UNCAGED_NO_RUN=1 to skip step 4.

& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    $Repo = if ($env:UNCAGED_REPO) { $env:UNCAGED_REPO } else { 'Mnilax/uncaged' }
    $HomeDir = if ($env:UNCAGED_HOME) { $env:UNCAGED_HOME } else { Join-Path $env:USERPROFILE '.uncaged' }
    $App = Join-Path $HomeDir 'app'
    $Bin = Join-Path $HomeDir 'bin'

    function Say($m) { Write-Host "> $m" -ForegroundColor DarkYellow }

    function Find-Python {
        foreach ($c in @(@('py', '-3'), @('python'), @('python3'))) {
            $exe = Get-Command $c[0] -ErrorAction SilentlyContinue
            if (-not $exe) { continue }
            # Skip the Microsoft Store stub, which opens the Store instead of running Python.
            if ($exe.Source -like '*WindowsApps*') { continue }
            $args2 = @($c | Select-Object -Skip 1) + @('-c', 'import sys; print(sys.executable) if sys.version_info >= (3, 9) else sys.exit(1)')
            $out = & $exe.Source @args2 2>$null
            if ($LASTEXITCODE -eq 0 -and $out) { return ($out | Select-Object -Last 1).Trim() }
        }
        return $null
    }

    $Py = Find-Python
    if (-not $Py) {
        Say 'Python 3.9+ not found. Installing uv (astral.sh) to get Python 3.12, no admin needed.'
        powershell -NoProfile -ExecutionPolicy ByPass -Command 'irm https://astral.sh/uv/install.ps1 | iex'
        $env:Path = (Join-Path $env:USERPROFILE '.local\bin') + ';' + $env:Path
        uv python install 3.12
        $Py = (uv python find 3.12).Trim()
    }
    Say "Python: $Py"

    New-Item -ItemType Directory -Force -Path $HomeDir, $Bin | Out-Null
    if (Get-Command git -ErrorAction SilentlyContinue) {
        if (Test-Path (Join-Path $App '.git')) {
            Say 'Updating uncaged'
            git -C $App pull --ff-only --quiet
        } else {
            if (Test-Path $App) { Remove-Item -Recurse -Force $App }
            Say 'Downloading uncaged'
            git clone --depth 1 --quiet "https://github.com/$Repo.git" $App
        }
    } else {
        Say 'Downloading uncaged (zip)'
        $tmp = Join-Path ([IO.Path]::GetTempPath()) ('uncaged-' + [guid]::NewGuid())
        New-Item -ItemType Directory -Path $tmp | Out-Null
        $zip = Join-Path $tmp 'u.zip'
        Invoke-WebRequest -UseBasicParsing "https://github.com/$Repo/archive/refs/heads/main.zip" -OutFile $zip
        Expand-Archive $zip -DestinationPath $tmp
        if (Test-Path $App) { Remove-Item -Recurse -Force $App }
        Move-Item (Get-ChildItem $tmp -Directory | Select-Object -First 1).FullName $App
        Remove-Item -Recurse -Force $tmp
    }

    $cmd = Join-Path $Bin 'uncaged.cmd'
    Set-Content -Path $cmd -Encoding ASCII -Value "@echo off`r`n`"$Py`" `"$App\uncaged.py`" %*"
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    if (-not ($userPath -split ';' | Where-Object { $_ -eq $Bin })) {
        [Environment]::SetEnvironmentVariable('Path', ($(if ($userPath) { "$userPath;" } else { '' }) + $Bin), 'User')
        Say 'Added uncaged to your PATH (new terminals will have it).'
    }
    $env:Path = "$Bin;" + $env:Path
    Say "Installed: $cmd"

    if (-not $env:UNCAGED_NO_RUN) { & $cmd }
}
