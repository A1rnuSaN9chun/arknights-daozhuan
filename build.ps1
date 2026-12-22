$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = '.\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    python -m venv .venv
    if ($LASTEXITCODE) { throw 'Failed to create Python environment' }
}
& $python -m pip install -r requirements.txt
if ($LASTEXITCODE) { throw 'Dependency installation failed' }
& $python -m unittest -v test_engine test_shop test_strategy
if ($LASTEXITCODE) { throw 'Tests failed' }
& $python -m PyInstaller --noconfirm --onefile --windowed --name WeishuAssistant --add-data 'logos.png;.' --add-data 'digits.png;.' --add-data 'shop.npz;.' --add-data 'pacts.npz;.' --noupx app.py
if ($LASTEXITCODE) { throw 'Build failed' }
