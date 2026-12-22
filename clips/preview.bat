@echo off
cd /d "%~dp0.."
set "LOG=clips\preview.log"
echo preview.bat ran at %date% %time%> "%LOG%"
set "SERVE="
set "PYEXE="
py -3 -c "import http.server" >nul 2>&1 && set "SERVE=py -3"
if not defined SERVE (python -c "import http.server" >nul 2>&1 && set "SERVE=python")
if not defined SERVE (uv --version >nul 2>&1 && set "SERVE=uv run --no-project python")
if not defined SERVE for /d %%D in ("%ProgramFiles%\Blender Foundation\Blender *") do for /d %%V in ("%%D\*") do if exist "%%V\python\bin\python.exe" set "PYEXE=%%V\python\bin\python.exe"
if not defined SERVE if defined PYEXE set SERVE="%PYEXE%"
if not defined SERVE (
  echo no Python found>> "%LOG%"
  echo No Python found. Double-click index.html to view the site instead.
  pause
  exit /b 1
)
echo using %SERVE%>> "%LOG%"
start "Skevia preview - close this window to stop" /min cmd /k "%SERVE% -m http.server 8765 --bind 127.0.0.1"
ping -n 7 127.0.0.1 >nul
curl -s http://127.0.0.1:8765/index.html | findstr /c:"Skevia" >nul && (echo site is being served>> "%LOG%") || (echo server did not answer>> "%LOG%")
start "" chrome "http://127.0.0.1:8765/"
