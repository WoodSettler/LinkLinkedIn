@echo off
setlocal DisableDelayedExpansion
set "PYTHONIOENCODING=utf-8"
set "PYTHONUTF8=1"

if defined SCOUT_PYTHON_EXE goto :run_env_py
if exist "%LOCALAPPDATA%\LinkLinkedIn\python_exe" goto :run_localappdata_py
if exist "%~dp0.python_exe" goto :run_cfg_py

python -u -B "%~dp0bridge_host.py" %*
exit /b %ERRORLEVEL%

:run_env_py
"%SCOUT_PYTHON_EXE%" -u -B "%~dp0bridge_host.py" %*
exit /b %ERRORLEVEL%

:run_localappdata_py
set "RESOLVED_PY="
set /p RESOLVED_PY=<"%LOCALAPPDATA%\LinkLinkedIn\python_exe"
"%RESOLVED_PY%" -u -B "%~dp0bridge_host.py" %*
exit /b %ERRORLEVEL%

:run_cfg_py
set "RESOLVED_PY="
set /p RESOLVED_PY=<"%~dp0.python_exe"
"%RESOLVED_PY%" -u -B "%~dp0bridge_host.py" %*
exit /b %ERRORLEVEL%
