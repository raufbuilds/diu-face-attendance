@echo off
setlocal

set "ROOT=%~dp0"
cd /d "%ROOT%"

echo Starting DIU Face Attendance...

if not exist "backend\.venv\Scripts\python.exe" (
    echo Creating backend virtual environment...
    python -m venv backend\.venv
    if errorlevel 1 (
        echo Failed to create backend\.venv. Install Python and try again.
        pause
        exit /b 1
    )
)

echo Installing backend dependencies...
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
if errorlevel 1 (
    echo Backend dependency installation failed.
    pause
    exit /b 1
)

if not exist "backend\.env" (
    echo Creating backend\.env from the example...
    copy /Y "backend\.env.example" "backend\.env" >nul
)

if not exist ".runtime\node22\node.exe" (
    echo Downloading project-local Node.js 22 runtime...
    powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$runtime = Join-Path '%ROOT%' '.runtime\node22'; $zip = Join-Path $env:TEMP 'node-v22.24.0-win-x64.zip'; Remove-Item -LiteralPath $zip -Force -ErrorAction SilentlyContinue; Invoke-WebRequest -Uri 'https://nodejs.org/dist/v22.24.0/node-v22.24.0-win-x64.zip' -OutFile $zip; New-Item -ItemType Directory -Force -Path $runtime | Out-Null; Expand-Archive -LiteralPath $zip -DestinationPath $runtime -Force; $folder = Get-ChildItem -LiteralPath $runtime -Directory | Select-Object -First 1; if ($folder) { Move-Item -LiteralPath (Join-Path $folder.FullName '*') -Destination $runtime -Force; Remove-Item -LiteralPath $folder.FullName -Force }"
)

set "NODE22=%ROOT%.runtime\node22"
set "NPM22=%NODE22%\node_modules\npm\bin\npm-cli.js"
set "NPM_CMD=%NODE22%\npm.cmd"

if not exist "frontend\node_modules" (
    echo Installing frontend dependencies...
    pushd frontend
    call "%NPM_CMD%" ci
    set "NPM_EXIT=%errorlevel%"
    popd
    if not "%NPM_EXIT%"=="0" (
        echo Frontend dependency installation failed.
        pause
        exit /b 1
    )
)

if exist "frontend\.next" (
    echo Clearing stale frontend build cache...
    powershell.exe -NoProfile -Command "Remove-Item -LiteralPath '%ROOT%frontend\.next' -Recurse -Force -ErrorAction SilentlyContinue"
)

echo.
echo Starting backend at http://localhost:5000
start "DIU Attendance Backend" /D "%ROOT%backend" cmd /k "call ""%ROOT%backend\.venv\Scripts\activate.bat"" && python app.py"

echo Starting frontend at http://localhost:3000
start "DIU Attendance Frontend" /D "%ROOT%frontend" cmd /k "set "NEXT_PUBLIC_API_BASE_URL=http://localhost:5000" && "%NPM_CMD%" run dev"
B
echo Waiting for the frontend to become available...
set "READY="
for /l %%A in (1,1,45) do (
    curl.exe --silent --fail --output nul http://localhost:3000
    if not errorlevel 1 (
        set "READY=1"
        goto frontend_ready
    )
    ping -n 3 127.0.0.1 >nul
)

:frontend_ready
if defined READY (
    start "" "http://localhost:3000"
    echo Project launched. Keep both server windows open.
) else (
    echo Frontend did not respond within 60 seconds.
    echo Check the frontend terminal window for an error.
)

pause
endlocal
