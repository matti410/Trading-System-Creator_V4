@echo off
REM =============================================================================
REM avvia_bot.bat - Avvia il bot della fabbrica in una finestra dedicata (docs/103_GUIDA_VM_BOT.md)
REM Doppio clic su questo file. Si ferma chiudendo la finestra: gli stop restano sul broker.
REM =============================================================================

REM == CONFIG: scrivi qui i tuoi tre percorsi ==================================
REM 1. La cartella esportata dalla cella 10 (bot_<data>_<numeri>), copiata sulla VM.
set CARTELLA=C:\bot\bot_20261219_1200_1-2-3-4-5-6-7

REM 2. Il file delle credenziali di MT5, FUORI dal repo (righe login=, password=, server=, path=).
set CREDENZIALI=C:\bot\credenziali_mt5.txt

REM 3. L'ambiente conda e la cartella di Miniconda.
set PYTHON_ENV=bot
set MINICONDA=%USERPROFILE%\miniconda3

REM =============================================================================
REM Non modificare sotto questa riga
REM =============================================================================
title BOT FABBRICA - %CARTELLA%
cd /d "%~dp0.."

echo ============================================================
echo  Bot della fabbrica
echo  Esportazione: %CARTELLA%
echo  Ambiente    : %PYTHON_ENV%
echo  Repo        : %CD%
echo ============================================================
echo.

call "%MINICONDA%\Scripts\activate.bat" %PYTHON_ENV%
set PYTHONIOENCODING=utf-8
python -m bot "%CARTELLA%" "%CREDENZIALI%"

echo.
echo [!] Il bot si e' fermato. Leggi le ultime righe qui sopra (o il log nella cartella esportata).
echo     Premi un tasto per chiudere la finestra.
pause >nul
