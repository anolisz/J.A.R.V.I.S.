# J.A.R.V.I.S. Code Skeleton

A modular starter repository for a local-first, Hungarian-speaking desktop assistant. It is a
scaffold, not a finished assistant: search for `TODO(JARVIS)`. Work is split into milestones
(see [docs/ROADMAP.md](docs/ROADMAP.md)); **current state: M2 (reproducible baseline)**.

## Stack
- Python 3.11+ (tested on 3.12), FastAPI, asyncio, Pydantic, SQLite
- Ollama local LLM adapter (text chat is implemented in M1)
- Faster-Whisper STT, Silero VAD, pluggable wake-word adapter, Piper TTS (M5, not started)
- Tauri 2 + React + TypeScript; HTTP commands and WebSocket events

## Prerequisites (Windows 11)
| Tool | Needed for | Check |
|---|---|---|
| Python 3.11+ | backend | `python --version` |
| Node.js 20.19+ or 22.12+ (Vite 8 requirement) | frontend | `node --version` |
| Ollama | LLM (from M1) | `ollama --version` |
| Rust + MSVC build tools + WebView2 | Tauri desktop shell (from M2) | `rustc --version` |

## Backend: install, test, run (PowerShell)
```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]" -c constraints.txt
Copy-Item .env.example .env
python -m pytest -v          # expect: all passed, 5 xfailed (known security gaps, fixed in M3)
ruff check .                 # expect: All checks passed!
ruff format --check .        # expect: files already formatted
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
Run these from the `backend` folder: `.env` and `./data/` are resolved relative to it.
Health check: http://127.0.0.1:8000/api/health returns `{"status":"ok","llm":"available"}` when
Ollama is running, `"unavailable"` otherwise. `scripts\dev-backend.ps1` does the setup and run steps.

If `Activate.ps1` is blocked, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

## Frontend: install, build, run
```powershell
cd frontend
npm ci
npm run build                # type-checks (tsc) then builds into frontend/dist
npm run dev                  # http://127.0.0.1:1420
```
`scripts\dev-frontend.ps1` runs `npm ci` when needed and starts the dev server. The Tauri shell
(`npm run tauri dev`) is repaired in M2 and does not build yet.

## Configuration (`backend/.env`, see `backend/.env.example`)
| Variable | Default | Meaning |
|---|---|---|
| `JARVIS_APP_NAME` | `J.A.R.V.I.S.` | Display name |
| `JARVIS_ENV` | `development` | Environment label |
| `JARVIS_HOST` | `127.0.0.1` | Intended bind address. Currently informational: pass `--host 127.0.0.1` to uvicorn. Never expose the backend to a network. |
| `JARVIS_PORT` | `8000` | Intended port (informational, as above) |
| `JARVIS_CORS_ORIGINS` | `http://localhost:1420,http://127.0.0.1:1420,tauri://localhost` | Comma-separated browser origins allowed to call the HTTP API. `*` is refused. |
| `JARVIS_OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Ollama server |
| `JARVIS_OLLAMA_MODEL` | `qwen3:8b` | Default model; to be benchmarked on 6 GB VRAM in M1 |
| `JARVIS_DATABASE_PATH` | `./data/jarvis.sqlite3` | SQLite file (git-ignored) |
| `JARVIS_ALLOWED_FILE_ROOTS` | empty | Semicolon-separated **absolute** folders file tools may read. Empty means no file access. |
| `JARVIS_APPROVAL_TIMEOUT_SECONDS` | `30` | Approval expiry (used from M3) |

A test (`tests/test_docs_sync.py`) fails if this table, `.env.example` and `app/config.py` drift apart.

## Updating pinned dependencies
Versions are pinned on purpose: `backend/constraints.txt` and `frontend/package-lock.json`
(plus exact versions in `frontend/package.json`) record a combination that was built and tested together.
To upgrade deliberately:
```powershell
# backend: fresh venv, install unpinned, test, then refresh the pins
python -m venv .venv-upgrade; .venv-upgrade\Scripts\Activate.ps1
pip install -e ".[dev]"; python -m pytest
pip freeze --exclude-editable > constraints.txt   # then re-add the header comment
# frontend
npm install <package>@<version> --save-exact; npm run build
```

## Safety defaults
- No arbitrary shell execution tool; unknown tools must be denied.
- All tools go through the central executor; file tools are restricted to allowlisted roots.
- Model output and transcripts are untrusted; destructive actions need visible, session-bound approval.
- Backend binds to loopback only. The approval broker fails closed until its UI flow exists.
- **Known gaps** (tracked as strict `xfail` tests, fixed in M3): the executor does not yet fail
  closed on unknown policy values or audit outages, tool arguments do not yet reject extra fields,
  and `/ws` and `POST /api/cancel` do not yet check Origin or require a session token. Do not add
  privileged tools before M3.

Read `CLAUDE_HANDOFF.md`, `docs/SECURITY.md` and `docs/ROADMAP.md` before changing anything.
