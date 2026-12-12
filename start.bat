@echo off
setlocal

set "ROOT_DIR=%~dp0"

if not exist "%ROOT_DIR%backend\app\main.py" (
    echo [ERROR] Could not locate backend\app\main.py from "%ROOT_DIR%".
    exit /b 1
)

if not exist "%ROOT_DIR%frontend\package.json" (
    echo [ERROR] Could not locate frontend\package.json from "%ROOT_DIR%".
    exit /b 1
)

pushd "%ROOT_DIR%backend"
start "Talent Market Scout - Backend" cmd /k "if not exist .venv\Scripts\activate.bat (echo [ERROR] Virtual environment not found at backend\.venv. & echo Run: cd backend ^&^& python -m venv .venv ^&^& .venv\Scripts\activate.bat ^&^& pip install -r requirements.txt) else (call .venv\Scripts\activate.bat && uvicorn app.main:app --reload --host 127.0.0.1 --port 8000)"
popd

pushd "%ROOT_DIR%frontend"
start "Talent Market Scout - Frontend" cmd /k "if not exist node_modules (echo [ERROR] Dependencies not found at frontend\node_modules. & echo Run: cd frontend ^&^& npm install) else (npm run dev)"
popd

echo.
echo Talent Market Scout Agent launchers started:
echo   Frontend:     http://localhost:5173
echo   Backend API:  http://127.0.0.1:8000
echo   Swagger Docs: http://127.0.0.1:8000/docs
echo.

endlocal
exit /b 0
