@echo off
REM Drag-and-drop your .hy3 file onto this icon to convert it to .sd3 and
REM automatically verify it. Run setup_windows.bat once first if you haven't.

REM --- EDIT THESE TWO LINES for your team before first use ---
set TEAM_CODE=YOURCODE
set LEAGUE_CODE=XX

cd /d "%~dp0"

if not exist "venv\Scripts\python.exe" (
    echo Setup hasn't been run yet. Double-click setup_windows.bat first.
    pause
    exit /b 1
)

if "%TEAM_CODE%"=="YOURCODE" (
    echo Before first use, open this file in a text editor and set
    echo TEAM_CODE and LEAGUE_CODE near the top to match your team.
    pause
    exit /b 1
)

set HY3FILE=%~1
if "%HY3FILE%"=="" (
    set /p HY3FILE="Drag your .hy3 file here and press Enter, or type/paste its full path: "
)

echo.
echo Converting "%HY3FILE%" for team %LEAGUE_CODE%%TEAM_CODE% ...
echo.
venv\Scripts\hy3-to-sd3.exe "%HY3FILE%" %TEAM_CODE% %LEAGUE_CODE%

echo.
if errorlevel 1 (
    echo *** VERIFICATION FAILED - see the messages above and the .log file. Do NOT upload the .sd3 file. ***
) else (
    echo Done - the .sd3 file is verified and ready to upload to TeamUnify.
)
pause
