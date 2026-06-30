@echo off
setlocal
set "PROJECT_DIR=%~dp0"
set "PYTHONPATH=%PROJECT_DIR%src;%PYTHONPATH%"
set "PYTHONDONTWRITEBYTECODE=1"

set "BUNDLED_PY=C:\Users\ryan9\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if exist "%BUNDLED_PY%" (
  "%BUNDLED_PY%" -m nsw_land_value_downloader.cli %*
  exit /b %ERRORLEVEL%
)

where python >nul 2>nul
if %ERRORLEVEL% EQU 0 (
  python -m nsw_land_value_downloader.cli %*
  exit /b %ERRORLEVEL%
)

echo Python was not found on PATH and bundled Codex Python was not found.
exit /b 1
