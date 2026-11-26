# Builds dist\VoxDesk\ (VoxDesk.exe + voxdesk-mcp.exe) and dist\VoxDesk-<version>-win64.zip
# Usage:  .\build.ps1
$ErrorActionPreference = "Continue"   # native tools write progress to stderr; exit codes are checked
Set-Location $PSScriptRoot

python scripts\scan_secrets.py
if ($LASTEXITCODE -ne 0) { throw "Secret scan failed: fix the problems above before building." }
python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Tests failed." }

$version = (python -c "import voxdesk; print(voxdesk.__version__)").Trim()
Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue

# the app (windowed) - it also runs each call session: VoxDesk.exe --session job.json
python -m PyInstaller --noconfirm --clean --windowed --name VoxDesk `
  --icon voxdesk\assets\icon.ico `
  --add-data "voxdesk\ui;voxdesk\ui" --add-data "voxdesk\assets;voxdesk\assets" `
  --collect-submodules elevenlabs --collect-submodules uiautomation `
  --hidden-import pystray._win32 --hidden-import keyring.backends.Windows `
  VoxDesk.pyw
if ($LASTEXITCODE -ne 0) { throw "PyInstaller (app) failed." }

# the MCP server (console, stdio)
python -m PyInstaller --noconfirm --onefile --console --name voxdesk-mcp `
  --icon voxdesk\assets\icon.ico --exclude-module mcp.cli `
  --collect-submodules mcp.server --collect-submodules mcp.shared --collect-submodules mcp.os `
  voxdesk_mcp.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller (mcp) failed." }

Move-Item dist\voxdesk-mcp.exe dist\VoxDesk\voxdesk-mcp.exe
Copy-Item README.md, LICENSE dist\VoxDesk\
Compress-Archive -Path dist\VoxDesk -DestinationPath "dist\VoxDesk-$version-win64.zip" -Force
Write-Host "Built dist\VoxDesk\VoxDesk.exe and dist\VoxDesk-$version-win64.zip"
