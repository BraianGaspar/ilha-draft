@echo off
cd /d "%~dp0"
where py >nul 2>nul && (start "" pyw -3 app.py & exit /b)
where pythonw >nul 2>nul && (start "" pythonw app.py & exit /b)
echo Python nao encontrado. Instale em https://www.python.org/downloads/ marcando "Add python.exe to PATH".
pause
