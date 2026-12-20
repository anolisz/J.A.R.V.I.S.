# J.A.R.V.I.S. Code Skeleton

This is a modular starter repository, not a finished assistant. Search for `TODO(JARVIS)`.

## Stack
- Python 3.11+, FastAPI, asyncio, Pydantic, SQLite
- Ollama local LLM adapter
- Faster-Whisper STT, Silero VAD, pluggable wake-word adapter, Piper TTS
- Tauri 2 + React + TypeScript
- HTTP commands and WebSocket events

## Start backend (PowerShell)
```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
Health: http://127.0.0.1:8000/api/health

## Start frontend
```bash
cd frontend
npm install
npm run dev
```
For the Tauri desktop shell, install Tauri 2 prerequisites and run `npm run tauri dev`.

## Safety defaults
- No arbitrary shell execution tool.
- Unknown tools must be denied.
- All tools must go through the central executor.
- File tools must be restricted to configured allowlisted roots.
- Model output and transcripts are untrusted.
- Destructive actions require visible, session-bound approval.
- Backend binds to loopback; do not expose it to a network.
- The current approval broker fails closed until its UI flow is implemented.

Most integrations are deliberately stubs. Read `CLAUDE_HANDOFF.md`, `docs/SECURITY.md`, and `docs/ROADMAP.md`.
