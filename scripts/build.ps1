# Build a single-file Windows exe: dist\jarvis-ultron.exe
# Usage: powershell -ExecutionPolicy Bypass -File scripts\build.ps1
$ErrorActionPreference = "Stop"
$env:PATH = "$env:USERPROFILE\.local\bin;" + $env:PATH
uv run --extra voice --extra tools --with "pyinstaller>=6" python -m PyInstaller `
  --onefile --name jarvis-ultron `
  --exclude-module scipy --exclude-module sklearn --exclude-module torch `
  --exclude-module kokoro --exclude-module openwakeword --exclude-module playwright `
  --collect-submodules jarvis_ultron `
  --distpath dist --workpath build\pyinstaller --specpath build `
  scripts\jarvis_entry.py
Write-Host "Built: dist\jarvis-ultron.exe"
Write-Host "Example: .\dist\jarvis-ultron.exe --brain ollama --once ""what time is it"""
