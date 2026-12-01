# YT Saver – installer / diegimo programa
# Run via install.bat. Safe to run again (e.g. to repair or recreate shortcuts).
$ErrorActionPreference = 'Stop'
$base = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $base

function Say($en, $lt) { Write-Host "  $en" -ForegroundColor Cyan; Write-Host "  $lt" -ForegroundColor DarkGray }
function Ok($msg) { Write-Host "  [OK] $msg" -ForegroundColor Green }
function Fail($en, $lt) { Write-Host ""; Write-Host "  [!] $en" -ForegroundColor Red; Write-Host "      $lt" -ForegroundColor Red; Read-Host "  Enter"; exit 1 }
function Ask($en, $lt) { $a = Read-Host "  $en / $lt [Y/n]"; return ($a -eq '' -or $a -match '^[YyTt]') }
function Refresh-Path { $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User') }
function Has-Winget { return [bool](Get-Command winget -ErrorAction SilentlyContinue) }

Write-Host ""
Write-Host "  ===== YT Saver installer / diegimas =====" -ForegroundColor White
Write-Host ""

# ---------------------------------------------------------------- Python
function Find-Python {
    foreach ($cmd in @(@('py', '-3'), @('python'), @('python3'))) {
        $exe = $cmd[0]; $args_ = @($cmd | Select-Object -Skip 1)
        if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
        try {
            $out = & $exe @args_ -c "import sys; print(sys.version_info >= (3, 10), sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $out -match '^True (.+)$') { return $Matches[1].Trim() }
        } catch { }
    }
    return $null
}

$python = Find-Python
if (-not $python) {
    Say "Python 3.10+ was not found." "Python 3.10+ nerastas."
    if ((Has-Winget) -and (Ask "Install Python now with winget?" "Idiegti Python dabar?")) {
        winget install --id Python.Python.3.13 -e --scope user --accept-package-agreements --accept-source-agreements
        Refresh-Path
        $python = Find-Python
    }
    if (-not $python) { Fail "Install Python from https://www.python.org/downloads/ (tick 'Add to PATH') and run install.bat again." "Idiekite Python is https://www.python.org/downloads/ (pazymekite 'Add to PATH') ir paleiskite install.bat is naujo." }
}
Ok "Python: $python"

# --------------------------------------------- JavaScript runtime (YouTube)
if ((Get-Command deno -ErrorAction SilentlyContinue) -or (Get-Command node -ErrorAction SilentlyContinue)) {
    Ok "JavaScript runtime (Deno/Node.js)"
} else {
    Say "YouTube needs a JavaScript runtime (Deno or Node.js). None was found." "YouTube reikia JavaScript aplinkos (Deno arba Node.js) - nerasta."
    if ((Has-Winget) -and (Ask "Install Deno now with winget?" "Idiegti Deno dabar?")) {
        winget install --id DenoLand.Deno -e --accept-package-agreements --accept-source-agreements
        Refresh-Path
    } else {
        Say "Without it YouTube downloads may fail. Get it at https://deno.com" "Be jos YouTube atsisiuntimai gali neveikti. Parsisiuskite is https://deno.com"
    }
}

# ------------------------------------------------- virtual environment
$venvPy = Join-Path $base '.venv\Scripts\python.exe'
if (-not (Test-Path $venvPy)) {
    Say "Creating Python environment (.venv)..." "Kuriama Python aplinka (.venv)..."
    & $python -m venv (Join-Path $base '.venv')
    if ($LASTEXITCODE -ne 0) { Fail "Could not create .venv" "Nepavyko sukurti .venv" }
}
Say "Installing components (1-3 min)..." "Diegiami komponentai (1-3 min.)..."
& $venvPy -m pip install --upgrade --disable-pip-version-check -q pip
& $venvPy -m pip install --disable-pip-version-check -q -r (Join-Path $base 'requirements.txt')
if ($LASTEXITCODE -ne 0) { Fail "Component installation failed (check internet connection)." "Nepavyko idiegti komponentu (patikrinkite interneto rysi)." }
Ok "Python packages"

Say "Downloading ffmpeg (audio/video converter)..." "Atsisiunciamas ffmpeg (garso/vaizdo keitiklis)..."
& $venvPy -c "import netfix; netfix.apply(); import static_ffmpeg; static_ffmpeg.add_paths()"
if ($LASTEXITCODE -ne 0) { Fail "ffmpeg download failed." "Nepavyko atsisiusti ffmpeg." }
Ok "ffmpeg"
New-Item -ItemType File -Force (Join-Path $base '.last_update') | Out-Null

# ----------------------------------------------------------- shortcuts
$ws = New-Object -ComObject WScript.Shell
$desktop = [Environment]::GetFolderPath('Desktop')
foreach ($dir in @($base, $desktop)) {
    $lnk = $ws.CreateShortcut((Join-Path $dir 'YT Saver.lnk'))
    $lnk.TargetPath = Join-Path $base 'start.bat'
    $lnk.WorkingDirectory = $base
    $lnk.IconLocation = (Join-Path $base 'static\icon.ico') + ',0'
    $lnk.WindowStyle = 7
    $lnk.Description = 'YT Saver'
    $lnk.Save()
}
Ok "Shortcuts / nuorodos: 'YT Saver' (Desktop + $base)"

Write-Host ""
Write-Host "  ===== Done! / Baigta! =====" -ForegroundColor Green
Write-Host ""
if (Ask "Start YT Saver now?" "Paleisti YT Saver dabar?") {
    Start-Process (Join-Path $desktop 'YT Saver.lnk')
}
