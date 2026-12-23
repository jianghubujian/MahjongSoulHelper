@echo off
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
  start "" py -3 -w "%~dp0mahjong_helper_gui.py"
  exit /b 0
)
where python >nul 2>nul
if not errorlevel 1 (
  start "" python "%~dp0mahjong_helper_gui.py"
  exit /b 0
)
echo 未找到 Python 3，请先安装 Python 3.12 并执行 pip install -r requirements.txt
pause
