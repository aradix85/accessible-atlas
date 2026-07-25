@echo off
rem Start Atlas Explorer from this checkout, using the project venv.
rem
rem Deliberately python.exe and not pythonw.exe: pythonw has no console,
rem so a crash during startup leaves you with nothing at all. The console
rem window that stays open behind the application is the price of being
rem able to read an error message.
cd /d "%~dp0"
".venv\Scripts\python.exe" -m accessibleatlas.ui.gui
if errorlevel 1 (
    echo.
    echo Atlas Explorer stopped with an error. The lines above say why.
    pause
)
