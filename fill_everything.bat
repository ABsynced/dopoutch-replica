@echo off
rem Fills everything still missing from the local Dofus install. Uses no AI and no tokens.
rem Safe to stop and start again: finished files are skipped.
set "PY=D:\REA\eliotrope-lab-main\_work\venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Python was not found at %PY%
  pause
  exit /b 1
)
cd /d "%~dp0tools"
rem Reads the sound banks; needed by fill_sounds only.
"%PY%" -m pip install --quiet fsb5
for %%S in (fill_items fill_skins fill_pets fill_extras fill_bones translate fill_sounds) do (
  echo.
  echo === %%S
  "%PY%" %%S.py
)
echo.
echo All done. Start the game with start.bat
pause
