@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist "dist\雀魂检讨助手\雀魂检讨助手.exe" (
  echo 未找到打包产物，请先运行: pyinstaller --noconfirm --clean 雀魂检讨助手.spec
  pause
  exit /b 1
)
start "" "dist\雀魂检讨助手\雀魂检讨助手.exe"
