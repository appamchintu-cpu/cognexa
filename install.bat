@echo off
REM Cognexa Installation Script for Windows
REM Checks dependencies, creates virtual environment, and sets up the project

echo ============================================
echo     Cognexa Installation Script
echo ============================================
echo.

REM Check Python
echo Checking Python version...
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed
    echo Please install Python 3.11 or higher from https://www.python.org/
    pause
    exit /b 1
)
echo [OK] Python found

REM Check Node.js
echo Checking Node.js version...
node --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Node.js is not installed
    echo Please install Node.js 18 or higher from https://nodejs.org/
    pause
    exit /b 1
)
echo [OK] Node.js found

REM Check npm
npm --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] npm is not installed
    pause
    exit /b 1
)
echo [OK] npm found

echo.
echo --------------------------------------------
echo Setting up Python virtual environment...
echo --------------------------------------------

REM Create virtual environment
if not exist ".venv" (
    python -m venv .venv
    echo [OK] Virtual environment created
) else (
    echo [!] Virtual environment already exists
)

REM Activate and install Python dependencies
echo Installing Python dependencies...
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip >nul 2>&1
pip install -r requirements.txt
echo [OK] Python dependencies installed

echo.
echo --------------------------------------------
echo Setting up Node.js dependencies...
echo --------------------------------------------

REM Install Node dependencies
cd frontend
call npm install
cd ..
echo [OK] Node.js dependencies installed

echo.
echo --------------------------------------------
echo Environment configuration
echo --------------------------------------------

REM Create .env if it doesn't exist
if not exist ".env" (
    echo Creating .env file from template...
    copy .env.example .env >nul
    echo [OK] .env file created
    echo.
    echo [IMPORTANT] Edit .env file and add your API keys:
    echo   - SERPAPI_API_KEY (Google Trends)
    echo   - TAVILY_API_KEY (Web research)
    echo   - YOUTUBE_API_KEY (YouTube data)
    echo   - HINDSIGHT_API_KEY (Optional - Memory cloud)
    echo.
    echo Run: notepad .env
) else (
    echo [!] .env file already exists - skipping
)

echo.
echo ============================================
echo Installation complete!
echo ============================================
echo.
echo Next steps:
echo   1. Edit .env file with your API keys: notepad .env
echo   2. Start Cognexa: start.bat
echo.
echo URLs after starting:
echo   - Frontend: http://localhost:5173
echo   - Backend:  http://localhost:8000
echo   - API Docs: http://localhost:8000/docs
echo.
pause
