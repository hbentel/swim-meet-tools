@echo off
REM One-time setup on Windows. Double-click this file once. After it
REM finishes, use the other .bat files (drag your .hy3 file onto them) for
REM every meet.

cd /d "%~dp0"

echo Checking for Python...
where python >nul 2>nul
if errorlevel 1 (
    echo.
    echo Python was not found on this computer.
    echo Install it from https://www.python.org/downloads/windows/
    echo IMPORTANT: on the first install screen, check the box that says
    echo "Add python.exe to PATH" before clicking Install.
    echo Then re-run this setup_windows.bat file.
    pause
    exit /b 1
)

echo Creating virtual environment in windows\venv ...
python -m venv venv
if errorlevel 1 (
    echo Failed to create the virtual environment. See the error above.
    pause
    exit /b 1
)

echo Installing required packages ...
REM hytek_parser's metadata claims attrs^<22, which is stale -- everything
REM works fine with a modern attrs (needed by the sdif library). Installing
REM in two steps avoids pip's resolver treating that as a hard conflict.
call venv\Scripts\python.exe -m pip install --quiet --upgrade pip
call venv\Scripts\python.exe -m pip install --quiet hytek_parser sdif reportlab
call venv\Scripts\python.exe -m pip install --quiet -U "attrs>=23.1.0"
call venv\Scripts\python.exe -m pip install --quiet -e ..\. --no-deps

echo.
echo Verifying everything imports correctly ...
call venv\Scripts\python.exe -c "import swim_meet_tools; print('OK - all packages installed correctly')"
if errorlevel 1 (
    echo.
    echo Something went wrong during install. See the error above.
    pause
    exit /b 1
)

echo.
echo Setup complete! You can now use:
echo   - "Convert to SD3.bat"      (drag your .hy3 file onto it)
echo   - "Generate PDF Report.bat" (drag your .hy3 file onto it)
echo.
echo Before first use, open "Convert to SD3.bat" in a text editor and set
echo your TEAM_CODE and LEAGUE_CODE near the top.
pause
