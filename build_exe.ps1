$ErrorActionPreference = "Stop"

Set-Location $PSScriptRoot
python -m pip install --upgrade pip
python -m pip install -e ".[build]"
python -m PyInstaller --clean --noconfirm DocTran.spec

Write-Host "`n編譯完成：$PSScriptRoot\dist\DocTran\DocTran.exe"
Write-Host "散佈時請保留 dist\DocTran 整個資料夾。"
Write-Host "Pandoc、PDF engine 與 LibreDWG 仍為外部選用工具。"
