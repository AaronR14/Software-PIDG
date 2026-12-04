@echo off
REM Respaldo de la base y los archivos clínicos. Prográmalo en el Programador
REM de tareas de Windows, por ejemplo todos los días a las 13:00 y a las 19:00.
cd /d "%~dp0\.."
call .venv\Scripts\activate.bat
python servidor.py --respaldar
