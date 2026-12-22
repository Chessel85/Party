@echo off
rem Drag your own .toml file onto this file to run that party instead of the sample.
cd /d "%~dp0"
echo Starting the party. Press Esc to end it.
"%~dp0party.exe" %*
if errorlevel 1 goto end
for /f "delims=" %%f in ('dir /b /o-d reports\*.md') do (
    start "" notepad "reports\%%f"
    goto end
)
:end
echo.
pause
