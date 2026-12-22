@echo off
rem Runs two minutes of party without the window, then opens the report.
cd /d "%~dp0"
echo Running the party without a window. This takes a few seconds.
"%~dp0party.exe" --headless --duration 120 %*
if errorlevel 1 goto end
for /f "delims=" %%f in ('dir /b /o-d reports\*.md') do (
    start "" notepad "reports\%%f"
    goto end
)
:end
echo.
pause
