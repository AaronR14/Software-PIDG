@echo off
REM Arranca el servidor del consultorio. Ponlo en "Inicio" de Windows o en el
REM Programador de tareas para que arranque solo al encender la PC.
cd /d "%~dp0\.."
call .venv\Scripts\activate.bat
python servidor.py
pause
