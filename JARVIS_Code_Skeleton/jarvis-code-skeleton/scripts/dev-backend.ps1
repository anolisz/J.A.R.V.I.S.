Set-Location "$PSScriptRoot/../backend"
if (!(Test-Path ".venv")) { python -m venv .venv }
. .venv/Scripts/Activate.ps1
pip install -e ".[dev]"
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
