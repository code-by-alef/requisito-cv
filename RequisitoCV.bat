@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "OLLAMA_NO_CLOUD=1"
set "RCV_PYTHON=.venv\Scripts\python.exe"
if exist ".venv312\Scripts\python.exe" set "RCV_PYTHON=.venv312\Scripts\python.exe"
if not exist "%RCV_PYTHON%" set "RCV_PYTHON=python"
"%RCV_PYTHON%" -c "import sys; sys.exit(sys.version_info < (3, 11, 5))" >nul 2>&1
if errorlevel 1 goto :setup
"%RCV_PYTHON%" -c "import reqcv.app" >nul 2>&1
if errorlevel 1 goto :setup
"%RCV_PYTHON%" -B -m reqcv.launcher %*
set "RCV_STATUS=%ERRORLEVEL%"
if not "%RCV_STATUS%"=="0" if /i not "%~1"=="--check" pause
popd
exit /b %RCV_STATUS%

:setup
echo Configure Python 3.11.5 ou superior e instale as dependencias de requirements.txt. Veja o README.
if /i not "%~1"=="--check" pause
popd
exit /b 1
