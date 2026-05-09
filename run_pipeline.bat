@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================================
echo   Supply Chain Analytics Pipeline
echo ============================================================
echo.

echo [Step 1] Checking Python...
python --version 2>nul
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Python not found! Please install Python first.
    pause
    exit /b 1
)
echo.

echo [Step 2] Installing dependencies...
python -m pip install pandas numpy pyyaml -q 2>&1
echo   Done.
echo.

echo [Step 3] Running pipeline...
echo.
python src\report.py
echo.

if exist "output\reports\supply_chain_dashboard.html" (
    echo ============================================================
    echo   Dashboard generated successfully!
    echo   Opening in browser...
    echo ============================================================
    start "" "output\reports\supply_chain_dashboard.html"
) else (
    echo ============================================================
    echo   [ERROR] Dashboard generation failed!
    echo   Check the error messages above.
    echo ============================================================
)
echo.
pause
