@echo off
cd /d %~dp0
if not exist .venv (python -m venv .venv)
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\uvicorn app.main:app --port 8000
pause
