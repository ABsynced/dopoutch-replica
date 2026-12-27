@echo off
rem Saves this folder to a PRIVATE GitHub repo. Run it again after changes to save a new version.
setlocal
set "OWNER=ABsynced"
set "REPO=dopoutch-replica"
set "URL=https://github.com/%OWNER%/%REPO%.git"
cd /d "%~dp0"

where git >nul 2>nul
if errorlevel 1 (
  echo Git is not installed. Get it from https://git-scm.com/download/win and run this again.
  goto stop
)

rem Seen without signing in, a private repo answers 404. 200 means everyone can see it.
set "CODE="
for /f %%C in ('curl -s -o nul -w "%%{http_code}" https://api.github.com/repos/%OWNER%/%REPO%') do set "CODE=%%C"
if "%CODE%"=="200" (
  echo STOPPED: %OWNER%/%REPO% is PUBLIC. Make it private in its GitHub settings first.
  goto stop
)
if not "%CODE%"=="404" (
  echo STOPPED: could not check that the repo is private. GitHub answered %CODE%. Try again later.
  goto stop
)

git ls-remote "%URL%" >nul
if errorlevel 1 (
  echo The repo was not found, or you are not signed in as %OWNER%.
  echo Create it first, keep it Private and empty: https://github.com/new?name=%REPO%^&visibility=private
  goto stop
)

if not exist ".git" git init -b main
git config core.autocrlf false
git config core.longpaths true
git config http.postBuffer 524288000
git config user.name >nul || git config user.name "%OWNER%"
git config user.email >nul || git config user.email "%OWNER%@users.noreply.github.com"
git remote get-url origin >nul 2>nul || git remote add origin "%URL%"

call :save "Scripts, site and data" . ":!site/anim" ":!site/anim-half" ":!site/anim-quarter" ":!site/audio" || goto stop
call :save "Sounds" site/audio || goto stop
call :save "Animations" site/anim || goto stop
call :save "Animation pictures, half size" site/anim-half || goto stop
call :save "Animation pictures, quarter size" site/anim-quarter || goto stop
echo.
echo DONE. Everything is saved at https://github.com/%OWNER%/%REPO%
:stop
echo.
pause
exit /b

:save
echo.
echo === %~1
git add -A -- %2 %3 %4 %5 %6
if errorlevel 1 exit /b 1
git diff --cached --quiet
if errorlevel 1 git commit -q -m "%~1"
git push -u origin main
if errorlevel 1 (
  echo The upload stopped here. Run this file again to continue.
  exit /b 1
)
exit /b 0
