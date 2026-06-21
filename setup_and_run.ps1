# PowerShell bootstrap script for the GitHub PR Event Agent demo
# ---------------------------------------------------------------
# This script performs the full setup and run sequence in a single call.
# Run it from a fresh PowerShell window:
#   cd E:\Projects
#   .\setup_and_run.ps1
# ---------------------------------------------------------------

function Write-Log {
    param([string]$msg)
    $time = Get-Date -Format "HH:mm:ss"
    Write-Host "[$time] $msg"
}

# 1. Disable the Microsoft Store python alias (stub)
Write-Log "Disabling Microsoft Store python alias (if present)"
$aliasKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\App Paths\python.exe"
if (Test-Path $aliasKey) {
    try {
        Remove-ItemProperty -Path $aliasKey -Name "(Default)" -ErrorAction Stop
        Write-Log "Removed Store alias registry entry."
    } catch {
        Write-Log "Failed to remove alias (maybe already absent)."
    }
} else {
    Write-Log "No Store alias registry entry found."
}

# 2. Locate the real python installation
Write-Log "Locating real python executable"
$realPython = $null
# Try where.exe first
$whereResult = & where.exe python 2>$null
if ($whereResult) {
    foreach ($line in $whereResult) {
        if ($line -notmatch "WindowsApps") {
            $realPython = $line.Trim()
            break
        }
    }
}
# Fallback common install locations
if (-not $realPython) {
    $pythonRoot = "$env:USERPROFILE\AppData\Local\Programs\Python"
    if (Test-Path $pythonRoot) {
        $found = Get-ChildItem -Path $pythonRoot -Filter "python.exe" -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($found) { $realPython = $found.FullName }
    }
}
if (-not $realPython) {
    $possible = @(
        "$env:USERPROFILE\AppData\Local\Programs\Python\Python313\python.exe",
        "$env:USERPROFILE\AppData\Local\Programs\Python\Python312\python.exe",
        "$env:USERPROFILE\AppData\Local\Programs\Python\Python311\python.exe",
        "C:\Program Files\Python313\python.exe",
        "C:\Program Files\Python312\python.exe",
        "C:\Program Files\Python311\python.exe",
        "C:\Python313\python.exe",
        "C:\Python312\python.exe",
        "C:\Python311\python.exe"
    )
    foreach ($p in $possible) {
        if (Test-Path $p) { $realPython = $p; break }
    }
}
if (-not $realPython) {
    Write-Log "ERROR: Could not locate a real python.exe. Please install Python from python.org and ensure it is on PATH."
    exit 1
}
Write-Log "Found python at $realPython"

# 3. Ensure the folder is on the user PATH
$pythonDir = Split-Path $realPython -Parent
$curPath = [Environment]::GetEnvironmentVariable('Path', 'User')
if ($curPath -notlike "*$pythonDir*") {
    Write-Log "Adding $pythonDir to user PATH"
    $newPath = "$pythonDir;$curPath"
    [Environment]::SetEnvironmentVariable('Path', $newPath, 'User')
    # Refresh current session PATH
    $env:Path = $newPath
    Write-Log "PATH updated for current session"
} else {
    Write-Log "Python directory already in PATH"
}

# Refresh environment for this script
$env:Path = [Environment]::GetEnvironmentVariable('Path','User')

# 4. Verify python works
Write-Log "Checking python version"
try {
    $ver = & python --version 2>&1
    Write-Log "Python version: $ver"
} catch {
    Write-Log "ERROR: python command still not found."
    exit 1
}

# 5. Create virtual environment if missing
$venvPath = Join-Path $PSScriptRoot "venv"
if (-not (Test-Path $venvPath)) {
    Write-Log "Creating virtual environment at $venvPath"
    & python -m venv venv
    if ($LASTEXITCODE -ne 0) { Write-Log "Failed to create venv"; exit 1 }
} else {
    Write-Log "Virtual environment already exists"
}

# 6. Activate the venv for this script
$activateScript = Join-Path $venvPath "Scripts\Activate.ps1"
if (Test-Path $activateScript) {
    Write-Log "Activating virtual environment"
    . $activateScript
} else {
    Write-Log "ERROR: Could not find activation script"
    exit 1
}

# 7. Upgrade pip and install requirements
Write-Log "Upgrading pip"
& python -m pip install --upgrade pip
Write-Log "Installing project dependencies"
if (Test-Path "requirements.txt") {
    & python -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { Write-Log "pip install failed"; exit 1 }
} else {
    Write-Log "requirements.txt not found - skipping pip install"
}

# 8. Launch the UI in a background process
Write-Log "Starting the lightweight UI (Flask)"
$uiScript = Join-Path $PSScriptRoot "ui\app.py"
$venvPython = Join-Path $venvPath "Scripts\python.exe"
if (Test-Path $uiScript) {
    $uiProc = Start-Process -FilePath $venvPython -ArgumentList "ui/app.py" -PassThru
    Write-Log "UI process started with PID $($uiProc.Id)"
    # Start background listener for real events
    $mainScript = Join-Path $PSScriptRoot "main.py"
    $listenerProc = Start-Process -FilePath $venvPython -ArgumentList "main.py" -PassThru
    Write-Log "Listener process started with PID $($listenerProc.Id)"
} else {
    Write-Log "ERROR: UI script not found at $uiScript"
    exit 1
}

# 9. (Optional) Run the mock demo to generate a report
# Uncomment the lines below to run a local mock demo.
# Write-Log "Running mock demo to generate report"
# & $venvPython main.py --test
# if ($LASTEXITCODE -ne 0) { Write-Log "Demo run failed" }

# 10. Open the UI in the default browser
Write-Log "Opening UI in default browser"
Start-Process "http://localhost:5000"

Write-Log "Setup complete."
Write-Host ""
Write-Host "---"
Write-Host "To stop the UI, locate the PID shown above and run: Stop-Process -Id [PID]"
Write-Host "Or simply close the PowerShell window that launched it."
Write-Host "---"
