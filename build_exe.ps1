# Builds dist\Mimi\Mimi.exe, dist\Mimi-portable.zip and dist\MimiSetup.exe
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$py = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { python -m venv .venv; & $py -m pip install -r requirements-dev.txt }
& $py -m PyInstaller build\mimi.spec --noconfirm --log-level WARN --distpath dist --workpath build\work
if ($LASTEXITCODE) { throw "Building Mimi.exe failed" }
& $py -c "import shutil; shutil.make_archive('build/work/app', 'zip', 'dist/Mimi'); shutil.make_archive('dist/Mimi-portable', 'zip', 'dist', 'Mimi')"
if ($LASTEXITCODE) { throw "Zipping failed" }
& $py -m PyInstaller build\setup.spec --noconfirm --log-level WARN --distpath dist --workpath build\work
if ($LASTEXITCODE) { throw "Building the installer failed" }
Get-ChildItem dist | Select-Object Name, Length
