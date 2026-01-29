@echo off
title Agenda Day Hospital - Server
color 0A

echo.
echo ========================================
echo   AGENDA DAY HOSPITAL - AVVIO SERVER
echo ========================================
echo.

REM Verifica se Python e installato
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERRORE] Python non trovato!
    echo.
    echo Installa Python da: https://www.python.org/downloads/
    echo Assicurati di spuntare "Add Python to PATH"
    echo.
    pause
    exit
)

echo [OK] Python trovato
echo.

REM Installa dipendenze se necessario
echo Controllo dipendenze...
pip install flask flask-cors >nul 2>&1
if errorlevel 1 (
    echo [ATTENZIONE] Errore installazione dipendenze
    echo Provo comunque ad avviare...
) else (
    echo [OK] Dipendenze installate
)
echo.

REM Avvia server
echo Avvio server...
echo.
python server.py

REM Se il server si chiude, attendi
echo.
echo.
echo Server chiuso.
pause
