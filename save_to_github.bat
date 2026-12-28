@echo off
rem Saves this folder to the PRIVATE GitHub repo. Starts again by itself whenever it stops.
rem Run it again after changes to save a new version.
cd /d "%~dp0"
:again
python "%~dp0tools\save_to_github.py"
if "%ERRORLEVEL%"=="0" goto stop
if "%ERRORLEVEL%"=="2" goto stop
if "%ERRORLEVEL%"=="9009" goto nopython
echo.
echo It stopped. Starting again in 30 seconds. Close this window to cancel.
timeout /t 30 /nobreak >nul
goto again
:nopython
echo Python was not found. It is the same Python that start.bat uses.
:stop
echo.
pause
