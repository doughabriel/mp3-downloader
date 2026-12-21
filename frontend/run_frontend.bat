@echo off
title MP3Frontend
setlocal
cd /d "%~dp0"

echo === Frontend Vite (YouTube to MP3 Converter) ===
echo Per fermare: premi Ctrl+C oppure esegui ARRESTA.bat
echo(
call npm run dev
if errorlevel 1 (
  echo(
  echo [ERRORE] Il frontend si e' arrestato con un errore (vedi messaggi sopra).
  echo Controlla: porta 5173 libera? node_modules installato (AVVIA.bat lo fa da se')?
)
echo Premere un tasto per chiudere la finestra...
pause >nul
