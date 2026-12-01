@echo off
title GrievanceIQ - One-Click Launcher
echo ====================================================
echo   Starting GrievanceIQ (Backend + Frontend)
echo ====================================================

cd /d "%~dp0"

if not exist ".env" (
    copy ".env.example" ".env" >nul
    echo [INFO] Created .env from .env.example (Demo/Fallback mode if GROQ_API_KEY is empty)
)

echo.
echo [1/4] Checking Backend Python environment...
cd backend
if not exist ".venv\Scripts\python.exe" (
    where python >nul 2>nul
    if errorlevel 1 (
        echo [ERROR] Python 3.10+ was not found on PATH. Install Python and retry.
        pause
        exit /b 1
    )
    python -m venv .venv
)
".venv\Scripts\python.exe" -m pip install -q -r requirements.txt

echo [2/4] Seeding SQLite database (if empty)...
".venv\Scripts\python.exe" seed.py

echo [3/4] Starting FastAPI Backend on http://localhost:8000 ...
start "GrievanceIQ Backend (FastAPI)" /d "%~dp0backend" cmd /k ".venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000"

echo [4/4] Checking Frontend dependencies & starting Vite on http://localhost:5173 ...
if not exist "%~dp0frontend\node_modules" (
    pushd "%~dp0frontend"
    call npm install
    popd
)
start "GrievanceIQ Frontend (Vite)" /d "%~dp0frontend" cmd /k "npm run dev"

timeout /t 6 >nul
start http://localhost:5173

echo.
echo GrievanceIQ is launching!
echo   Frontend: http://localhost:5173
echo   Backend API Docs: http://localhost:8000/docs
pause
