@echo off
REM Drag-and-drop your .hy3 file onto this icon to generate the results PDF.
REM Run setup_windows.bat once first if you haven't.

REM Optional: point this at your league's time-standards JSON to classify
REM results (Gold/Silver/Bronze etc). Leave blank to skip classification.
set STANDARDS_FILE=..\examples\ompa_2026_scy_standards.json

cd /d "%~dp0"

if not exist "venv\Scripts\python.exe" (
    echo Setup hasn't been run yet. Double-click setup_windows.bat first.
    pause
    exit /b 1
)

set HY3FILE=%~1
if "%HY3FILE%"=="" (
    set /p HY3FILE="Drag your .hy3 file here and press Enter, or type/paste its full path: "
)

echo.
echo Generating results PDF from "%HY3FILE%" ...
echo.
if "%STANDARDS_FILE%"=="" (
    venv\Scripts\make-meet-report.exe "%HY3FILE%"
) else (
    venv\Scripts\make-meet-report.exe "%HY3FILE%" --standards "%STANDARDS_FILE%"
)

echo.
if errorlevel 1 (
    echo *** Something went wrong - see the messages above. ***
) else (
    echo Done - the PDF was written next to the .hy3 file.
)
pause
