@echo off
cd /d "%~dp0"
echo Criando os executaveis (precisa de internet para baixar o PyInstaller)...
set PY=py -3
where py >nul 2>nul || set PY=python
%PY% -m pip install --upgrade pyinstaller || goto erro
%PY% -m PyInstaller --noconfirm --onefile --windowed --name IlhaDraft app.py || goto erro
%PY% -m PyInstaller --noconfirm --onefile --console --name IlhaDraft-Coletor coletor.py || goto erro
copy /y config.json dist\ >nul
if exist chave.txt copy /y chave.txt dist\ >nul
if exist estatisticas.json copy /y estatisticas.json dist\ >nul
echo.
echo Pronto: dist\IlhaDraft.exe e dist\IlhaDraft-Coletor.exe
echo Abra o IlhaDraft.exe. Para baixar partidas, use a engrenagem dentro dele.
pause
exit /b 0
:erro
echo.
echo Algo deu errado. Leia a mensagem acima.
pause
exit /b 1
