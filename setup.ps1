
$ErrorActionPreference = "Stop"

Write-Host "Setting up SiteDiary AI..." -ForegroundColor Cyan

# Check required tools
python --version
node --version
npm --version

# Backend dependencies
Write-Host "Installing Python dependencies..." -ForegroundColor Cyan
python -m venv backend/.venv

$python = "backend\.venv\Scripts\python.exe"

& $python -m pip install --upgrade pip
& $python -m pip install -r backend/requirements.txt

if (Test-Path "backend/requirements-dev.txt") {
    & $python -m pip install -r backend/requirements-dev.txt
}

# Frontend dependencies
Write-Host "Installing frontend dependencies..." -ForegroundColor Cyan

Push-Location frontend
try {
    if (Test-Path "package-lock.json") {
        npm ci
    } else {
        npm install
    }

    if ($LASTEXITCODE -ne 0) {
        throw "npm installation failed."
    }
}
finally {
    Pop-Location
}

Write-Host "SiteDiary AI dependencies installed successfully!" -ForegroundColor Green
