@echo off
REM Cognexa Start Script for Windows
REM Activates virtual environment and starts both backend and frontend

echo ============================================
echo     Starting Cognexa
echo ============================================
echo.

REM Check if .venv exists
if not exist ".venv" (
    echo Error: Virtual environment not found
    echo Run install.bat first
    pause
    exit /b 1
)

REM Check if .env exists
if not exist ".env" (
    echo Warning: .env file not found
    echo API providers will not work without API keys
    echo.
)

REM Activate virtual environment
call .venv\Scripts\activate.bat

echo Starting backend and frontend...
echo.
echo Frontend: http://localhost:5173
echo Backend:  http://localhost:8000
echo.
echo Press Ctrl+C to stop both services
echo.

REM Start using make (requires make for Windows, or use PowerShell alternative)
make dev
