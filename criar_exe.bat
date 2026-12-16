@echo off
cd /d "%~dp0"
echo Criando os executaveis (precisa de internet para baixar o PyInstaller)...
set PY=py -3
where py >nul 2>nul || set PY=python
%PY% -m pip install --upgrade pyinstaller
%PY% -m PyInstaller --noconfirm --onefile --windowed --name ConselheiroTop app.py
%PY% -m PyInstaller --noconfirm --onefile --console --name Coletor coletor.py
copy /y config.json dist\ >nul
if exist chave.txt copy /y chave.txt dist\ >nul
echo.
echo Pronto: dist\ConselheiroTop.exe e dist\Coletor.exe
echo Rode o Coletor.exe de vez em quando para atualizar as estatisticas do patch.
pause
