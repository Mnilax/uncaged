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
        if ($LASTEXITCODE -ne 0) { throw 'uv installation failed.' }
        $env:Path = (Join-Path $env:USERPROFILE '.local\bin') + ';' + $env:Path
        uv python install 3.12
        if ($LASTEXITCODE -ne 0) { throw 'Python installation failed.' }
        $Py = (uv python find 3.12).Trim()
        if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $Py -PathType Leaf)) { throw 'Python was not found.' }
    }
    Say "Python: $Py"

    New-Item -ItemType Directory -Force -Path $HomeDir, $Bin | Out-Null
    $next = $null
    $tmp = $null
    if (Get-Command git -ErrorAction SilentlyContinue) {
        if (Test-Path (Join-Path $App '.git')) {
            Say 'Updating uncaged'
            git -C $App pull --ff-only --quiet
            if ($LASTEXITCODE -ne 0) { throw 'git pull failed. Existing installation kept.' }
        } else {
            $next = Join-Path $HomeDir ('app-' + [guid]::NewGuid())
            Say 'Downloading uncaged'
            git clone --depth 1 --quiet "https://github.com/$Repo.git" $next
            if ($LASTEXITCODE -ne 0) { throw 'git clone failed. Existing installation kept.' }
        }
    } else {
        Say 'Downloading uncaged (zip)'
        $tmp = Join-Path ([IO.Path]::GetTempPath()) ('uncaged-' + [guid]::NewGuid())
        New-Item -ItemType Directory -Path $tmp | Out-Null
        $zip = Join-Path $tmp 'u.zip'
        Invoke-WebRequest -UseBasicParsing "https://github.com/$Repo/archive/refs/heads/main.zip" -OutFile $zip
        Expand-Archive $zip -DestinationPath $tmp
        $next = (Get-ChildItem -LiteralPath $tmp -Directory | Select-Object -First 1).FullName
    }
    if ($next) {
        if (!(Test-Path -LiteralPath (Join-Path $next 'uncaged.py') -PathType Leaf)) {
            throw 'Downloaded app is incomplete. Existing installation kept.'
        }
        $backup = Join-Path $HomeDir ('app-backup-' + [guid]::NewGuid())
        if (Test-Path -LiteralPath $App) {
            Move-Item -LiteralPath $App -Destination $backup
            Say "Previous app saved at $backup"
        }
        try {
            Move-Item -LiteralPath $next -Destination $App
        } catch {
            if (Test-Path -LiteralPath $backup) { Move-Item -LiteralPath $backup -Destination $App }
            throw
        }
        if ($tmp) {
            Remove-Item -LiteralPath $zip -Force
            [IO.Directory]::Delete($tmp)
        }
    }

    $cmd = Join-Path $Bin 'uncaged.cmd'
    # cmd reads UTF-8 paths after the code page switch. Restore the caller's code page on return.
    $lines = @(
        '@echo off'
        'setlocal DisableDelayedExpansion'
        'for /f "tokens=2 delims=:" %%C in (''chcp'') do set "_oldcp=%%C"'
        'chcp 65001 >nul'
        ('"{0}" "%~dp0..\app\uncaged.py" %*' -f $Py.Replace('%', '%%'))
        'set "_rc=%errorlevel%"'
        'if defined _oldcp chcp %_oldcp% >nul'
        'exit /b %_rc%'
    )
    [IO.File]::WriteAllLines($cmd, $lines, [Text.UTF8Encoding]::new($false))
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    if (-not ($userPath -split ';' | Where-Object { $_ -eq $Bin })) {
        [Environment]::SetEnvironmentVariable('Path', ($(if ($userPath) { "$userPath;" } else { '' }) + $Bin), 'User')
        Say 'Added uncaged to your PATH (new terminals will have it).'
    }
    $env:Path = "$Bin;" + $env:Path
    Say "Installed: $cmd"

    if (-not $env:UNCAGED_NO_RUN) { & $cmd }
}
