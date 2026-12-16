@echo off
cd /d "%~dp0"
if not exist chave.txt (
  echo Falta o arquivo chave.txt com a sua chave da API da Riot.
  echo Pegue a chave em https://developer.riotgames.com e veja o README.
  pause
  exit /b
)
set MIN=60
set /p MIN=Quantos minutos coletar? [60]: 
where py >nul 2>nul && (py -3 coletor.py --minutos %MIN%) || (python coletor.py --minutos %MIN%)
echo.
echo Pronto. Abra (ou reabra) o Conselheiro Top para usar as estatisticas novas.
pause
