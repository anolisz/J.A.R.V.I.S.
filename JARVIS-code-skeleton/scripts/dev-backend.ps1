$ErrorActionPreference = "Stop"
Set-Location "$PSScriptRoot/../backend"
if (!(Test-Path ".venv")) { python -m venv .venv }
. .venv/Scripts/Activate.ps1
pip install -e ".[dev]" -c constraints.txt
if (!(Test-Path ".env")) { Copy-Item ".env.example" ".env" }
python -m app.serve --reload
