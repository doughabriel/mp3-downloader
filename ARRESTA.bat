@echo off
title YouTube to MP3 Converter - arresto
setlocal
cd /d "%~dp0"

echo === Arresto dei servizi locali ===
echo(

echo [1/3] Chiusura finestre di servizio (MP3Backend / MP3Frontend)...
taskkill /fi "WINDOWTITLE eq MP3Backend*" /t /f >nul 2>nul
taskkill /fi "WINDOWTITLE eq MP3Frontend*" /t /f >nul 2>nul

echo [2/3] Fermo eventuale processo sulle porte 8000 e 5173...
powershell -NoProfile -Command "foreach($port in @(8000,5173)){Get-NetTCPConnection -LocalPort $port -State Listen -EA SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -EA SilentlyContinue }}" >nul 2>nul

echo [3/3] Verifica...
set "STILL=0"
powershell -NoProfile -Command "if (Get-NetTCPConnection -LocalPort 8000,5173 -State Listen -EA SilentlyContinue) { exit 1 } else { exit 0 }"
if errorlevel 1 set "STILL=1"
if "%STILL%"=="1" (
  echo [ATTENZIONE] Un servizio e' ancora in ascolto: riavvia ARRESTA.bat o chiudi le finestre manualmente.
) else (
  echo Servizi arrestati.
)
echo(
pause
endlocal
