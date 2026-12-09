# Build the Windows app on a Windows PC (the same steps as .github/workflows/build.yml):
#   powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
# Needs: Python 3.13 (python.org, "Add to PATH"), Git, and Tesseract from
# https://github.com/UB-Mannheim/tesseract/wiki installed in the default folder.
# Output: dist\Firestone Bot\ and FirestoneBot-windows.zip
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

$tess = "C:\Program Files\Tesseract-OCR"
if (-not (Test-Path "$tess\tesseract.exe")) { throw "Install Tesseract into $tess first" }
$env:PATH = "$tess;$env:PATH"

if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python -m pytest -q tests
if ($LASTEXITCODE -ne 0) { throw "tests failed" }

$dst = "build\vendor\tesseract"
Remove-Item -Recurse -Force $dst -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force "$dst\tessdata" | Out-Null
Copy-Item "$tess\tesseract.exe", "$tess\*.dll" $dst
Copy-Item "$tess\tessdata\eng.traineddata" "$dst\tessdata"

Remove-Item -Recurse -Force "dist\Firestone Bot" -ErrorAction SilentlyContinue
.\.venv\Scripts\pyinstaller packaging/firestone_bot.spec --noconfirm --distpath dist --workpath build
if ($LASTEXITCODE -ne 0) { throw "build failed" }

$p = Start-Process -FilePath "dist\Firestone Bot\Firestone Bot.exe" -ArgumentList "--self-test", "selftest.txt" -Wait -PassThru
Get-Content selftest.txt
if ($p.ExitCode -ne 0) { throw "self-test failed" }

Remove-Item FirestoneBot-windows.zip -ErrorAction SilentlyContinue
Compress-Archive -Path "dist\Firestone Bot" -DestinationPath FirestoneBot-windows.zip
Write-Host "Built dist\Firestone Bot and FirestoneBot-windows.zip"
