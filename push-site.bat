@echo off
cd /d "%~dp0"
echo Getting the latest from GitHub...
git pull --no-edit origin site-v3
echo.
echo Pushing your changes...
git push origin site-v3
echo.
echo Done. The live site updates in a few minutes.
pause
