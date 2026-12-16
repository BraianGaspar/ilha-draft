@echo off
cd /d "%~dp0"
set MIN=60
set /p MIN=Quantos minutos coletar? [60]: 
where py >nul 2>nul && (py -3 coletor.py --minutos %MIN%) || (python coletor.py --minutos %MIN%)
echo.
echo Pronto. Abra (ou reabra) o IlhaDraft para usar as estatisticas novas.
pause
