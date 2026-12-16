@echo off
cd /d "%~dp0"
where py >nul 2>nul && (start "" pyw -3 app.py --demo & exit /b)
start "" pythonw app.py --demo
