@echo off
setlocal
cd /d "%~dp0.."
set FILES=index.html styles.css script.js contact.html privacy.html assets/anvil-hero.mp4 assets/anvil-hero-720.mp4 assets/anvil-hero-start.jpg assets/anvil-hero-end.jpg

for /f %%b in ('git rev-parse --abbrev-ref HEAD') do set BRANCH=%%b
if not "%BRANCH%"=="main" (
  echo You are on branch %BRANCH%, not main. Nothing was pushed.
  goto :end
)

findstr /R /C:"FORM_KEY = .[0-9a-zA-Z]" script.js >nul || (
  echo The form key is still missing from line 7 of script.js. Nothing was pushed.
  goto :end
)

git add -- %FILES% || goto :failed
git diff --cached --quiet -- %FILES%
if errorlevel 1 (
  git commit -m "Send the contact form from the website" -- %FILES% || goto :failed
)
git push origin main || goto :failed
echo.
echo Done. GitHub is publishing the site now. Give it a few minutes.
goto :end

:failed
echo.
echo Nothing went live. Send Claude a screenshot of this window.

:end
pause
