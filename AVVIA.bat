@echo off
setlocal enableextensions
title YouTube to MP3 Converter - avvio
cd /d "%~dp0"

echo === YouTube to MP3 Converter - avvio ===
echo(
set "ROOT=%~dp0"
set "VENV_PY=%ROOT%backend\venv\Scripts\python.exe"

echo [1/6] Verifica delle dipendenze...
where node >nul 2>nul
if errorlevel 1 goto :err_node
where npm >nul 2>nul
if errorlevel 1 goto :err_npm
where yt-dlp >nul 2>nul
if not errorlevel 1 goto :ytdlp_ok
echo [AVVISO] yt-dlp non trovato nel PATH: imposta YTDLP_PATH in .env
:ytdlp_ok
where ffmpeg >nul 2>nul
if not errorlevel 1 goto :ffmpeg_ok
echo [AVVISO] ffmpeg non trovato nel PATH: imposta FFMPEG_PATH in .env
:ffmpeg_ok

echo [2/6] Virtual environment Python...
if exist "%VENV_PY%" goto :venv_ok
py -3 -m venv "%ROOT%backend\venv"
if errorlevel 1 goto :err_venv
:venv_ok
"%VENV_PY%" -m pip install -q -r "%ROOT%backend\requirements.txt"
if errorlevel 1 goto :err_pip

echo [3/6] Pacchetti frontend...
if exist "%ROOT%frontend\node_modules" goto :fe_ok
call npm --prefix "%ROOT%frontend" install
if errorlevel 1 goto :err_npmi
:fe_ok

echo [4/6] Verifica che i servizi non siano gia' in esecuzione...
set "ALREADY=0"
for /f "delims=" %%P in ('powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 8000 -State Listen -EA SilentlyContinue | Select-Object -First 1 -ExpandProperty OwningProcess"') do set "ALREADY=%%P"
if not "%ALREADY%"=="0" goto :err_running8000
set "ALREADY=0"
for /f "delims=" %%P in ('powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 5173 -State Listen -EA SilentlyContinue | Select-Object -First 1 -ExpandProperty OwningProcess"') do set "ALREADY=%%P"
if not "%ALREADY%"=="0" goto :err_running5173

echo [5/6] Avvio dei servizi (finestre MP3Backend e MP3Frontend)...
start "MP3Backend" /min "%ROOT%backend\run_backend.bat"
start "MP3Frontend" /min "%ROOT%frontend\run_frontend.bat"

echo Attendo che backend e frontend siano pronti...
powershell -NoProfile -Command "for($i=0;$i -lt 90;$i++){try{if((Invoke-WebRequest -Uri http://127.0.0.1:8000/api/health -TimeoutSec 2 -UseBasicParsing).StatusCode -eq 200){exit 0}}catch{};Start-Sleep -Seconds 1};Write-Host '[ERRORE] Backend non pronto: apri la finestra MP3Backend per leggere il messaggio.';exit 1"
if errorlevel 1 goto :err_backend
powershell -NoProfile -Command "for($i=0;$i -lt 90;$i++){try{if((Invoke-WebRequest -Uri http://127.0.0.1:5173 -TimeoutSec 2 -UseBasicParsing).StatusCode -lt 500){exit 0}}catch{};Start-Sleep -Seconds 1};Write-Host '[ERRORE] Frontend non pronto: apri la finestra MP3Frontend per leggere il messaggio.';exit 1"
if errorlevel 1 goto :err_frontend

echo [6/6] Tutto pronto: apro il browser su http://127.0.0.1:5173
start "" "http://127.0.0.1:5173"
echo Per arrestare: ARRESTA.bat (oppure chiudi le finestre MP3Backend / MP3Frontend)
echo I log tecnici sono in logs\app.log
echo(
timeout /t 3 >nul
endlocal
exit /b 0

:err_node
echo [ERRORE] Node.js non trovato nel PATH.
echo          Installa Node.js LTS da https://nodejs.org, poi riprova.
goto :fail
:err_npm
echo [ERRORE] npm non trovato (di solito e' incluso con Node.js).
goto :fail
:err_venv
echo [ERRORE] Impossibile creare il virtual environment Python.
echo          Installa Python (con il py launcher) da https://python.org, poi riprova.
goto :fail
:err_pip
echo [ERRORE] Impossibile installare le dipendenze Python.
echo          Controlla la connessione a internet e riprova.
goto :fail
:err_npmi
echo [ERRORE] Impossibile installare i pacchetti frontend (npm install).
echo          Controlla la connessione a internet e riprova.
goto :fail
:err_running8000
echo [ERRORE] La porta 8000 e' gia' occupata: il backend e' probabilmente gia' avviato.
echo          Esegui ARRESTA.bat (o chiudi la finestra MP3Backend) e riprova.
goto :fail
:err_running5173
echo [ERRORE] La porta 5173 e' gia' occupata: il frontend e' probabilmente gia' avviato.
echo          Esegui ARRESTA.bat (o chiudi la finestra MP3Frontend) e riprova.
goto :fail
:err_backend
goto :fail
:err_frontend
goto :fail

:fail
echo(
echo === AVVIO INTERROTTO: leggi il messaggio sopra, correggi il problema e riprova ===
pause
endlocal
exit /b 1
