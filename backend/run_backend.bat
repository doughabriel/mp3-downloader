@echo off
title MP3Backend
setlocal
cd /d "%~dp0"

echo === Backend FastAPI (YouTube to MP3 Converter) ===
echo Per fermare: premi Ctrl+C oppure esegui ARRESTA.bat
echo(
"%~dp0venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
if errorlevel 1 (
  echo(
  echo [ERRORE] Il backend si e' arrestato con un errore (vedi messaggi sopra).
  echo Controlla: porta 8000 libera? dipendenze installate? .env corretto?
)
echo Premere un tasto per chiudere la finestra...
pause >nul
