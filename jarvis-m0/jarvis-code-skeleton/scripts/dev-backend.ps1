$ErrorActionPreference = "Stop"
Set-Location "$PSScriptRoot/../backend"
if (!(Test-Path ".venv")) { python -m venv .venv }
. .venv/Scripts/Activate.ps1
pip install -e ".[dev]" -c constraints.txt
if (!(Test-Path ".env")) { Copy-Item ".env.example" ".env" }
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
