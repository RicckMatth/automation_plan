@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe py -m venv .venv
if errorlevel 1 goto fail
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto fail
echo Abra http://127.0.0.1:8765 no navegador.
.venv\Scripts\python.exe app.py
goto end
:fail
echo Falha ao instalar. Verifique se Python 3.11 ou superior esta instalado.
:end
pause
