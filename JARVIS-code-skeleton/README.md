# J.A.R.V.I.S. Code Skeleton

A modular starter repository for a local-first, Hungarian-speaking desktop assistant. It is a
scaffold, not a finished assistant: search for `TODO(JARVIS)`. Work is split into milestones
(see [docs/ROADMAP.md](docs/ROADMAP.md)); **current state: M2 (chat UI, streaming, reconnect, Tauri shell)**.

## Stack
- Python 3.11+ (tested on 3.12), FastAPI, asyncio, Pydantic, SQLite
- Ollama local LLM adapter (streaming text chat, implemented in M1)
- Faster-Whisper STT, Silero VAD, pluggable wake-word adapter, Piper TTS (M5, not started)
- Tauri 2 + React + TypeScript; HTTP commands and WebSocket events

## Prerequisites (Windows 11)
| Tool | Needed for | Check |
|---|---|---|
| Python 3.11+ | backend | `python --version` |
| Node.js 20.19+ or 22.12+ (Vite 8 requirement) | frontend | `node --version` |
| Ollama | LLM (from M1) | `ollama --version` |
| Rust + MSVC build tools (WebView2 ships with Windows 11) | Tauri desktop window (`npm run tauri dev`); not needed for the browser UI | `rustc --version` |

## Backend: install, test, run
Run from the repo root. **PowerShell:**
```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]" -c constraints.txt
Copy-Item .env.example .env
python -m pytest -v          # expect: all passed, 5 xfailed (known security gaps, fixed in M3)
ruff check .                 # expect: All checks passed!
ruff format --check .        # expect: files already formatted
python -m app.serve --reload   # http://127.0.0.1:8000 (host/port come from .env)
```
**Git Bash** differs only in two lines: activate with `source .venv/Scripts/activate` and copy
with `cp .env.example .env`. `.env` and the data folder are always taken from `backend/`, wherever you start the server. If `Activate.ps1` is blocked: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
`scripts\dev-backend.ps1` does the setup and run steps in PowerShell.

### The launcher (`python -m app.serve`)
It starts uvicorn with the host and port from `.env` and adds three safety nets:
it **refuses to start if the port is already taken** (an old server would keep answering with its
old settings, the classic "why does health show the wrong model?"), **refuses any host that is not
loopback**, and with `--reload` it also **restarts when `.env` changes**. On start it logs one line
with the model, Ollama URL, database path and the `.env` file it really loaded. `uvicorn
app.main:app` still works, but without those checks.

## Chat with the local model (M1)
1. Install and start Ollama, then pull a model: `ollama pull qwen3:8b` (or the one you chose).
2. Check the backend sees it: open http://127.0.0.1:8000/api/health. Expected for a working setup:
   `{"status":"ok","llm":"available","model":{"name":"qwen3:8b","installed":true}}`.
   `llm` is `model_missing` (with the exact `ollama pull` command in `detail`) when Ollama runs
   but the model is not downloaded, and `unavailable` when Ollama cannot be reached.
3. Chat from the interactive API page http://127.0.0.1:8000/docs (`POST /api/chat`), or:
   ```bash
   curl -s http://127.0.0.1:8000/api/chat -H "Content-Type: application/json" \
        -d '{"text":"Szia! Ki vagy te?"}'
   ```
   The reply has `message` and a `conversation_id`; send that id back to continue the conversation.
   The answer is streamed to WebSocket clients as `assistant_delta` events while it is generated.
4. `POST /api/cancel` stops running answers (`{"cancelled":true,"turns":1}`). A cancelled or failed
   turn is removed from the history.
5. Terminal chat without the server: `python -m app.cli` (commands `/reset`, `/health`, `/exit`).

Errors are JSON `{"error":{"code":...,"message":...}}`: `422` bad request, `413`
`message_too_long`, `409` `conversation_busy` (one answer at a time per conversation),
`503` `llm_unavailable` / `model_not_installed`, `504` `llm_timeout`, `502` `llm_bad_response` /
`llm_repetition`.

### Troubleshooting: the UI or health shows the wrong model / old behaviour
Almost always an older server is still listening on the same port. `python -m app.serve` now
refuses to start in that case and prints how to find and stop it. By hand (Git Bash):
`netstat -ano | grep :8000`, then `taskkill //PID <last column> //F //T`. Settings are read once at
start, so restart after editing `.env` (or use `--reload`, which watches `.env`).

### Troubleshooting: "token repeat limit reached"
Ollama aborts a generation when the model emits the same token more than about 30 times in a row
(a repetition loop). The backend returns `502 llm_repetition` and removes the turn from the history,
so sending the message again is safe. If it keeps happening: first check whether `ollama run <model>`
loops on the same prompt too (then it is the model or its sampling, not this backend), then try
`JARVIS_OLLAMA_TEMPERATURE=0.7`, `JARVIS_OLLAMA_TOP_K=20` and `JARVIS_OLLAMA_REPEAT_PENALTY=1.1`
(restart the server after editing `.env`). Text streamed before the abort was already sent to
WebSocket clients, so a UI must discard its partial answer when it receives the `error` event.

### Choosing a model for 6 GB of GPU memory
Do not guess, measure. With Ollama running and models pulled:
```bash
python -m app.bench --models qwen3:4b qwen3:8b --runs 2
```
It prints time to first token, total time, tokens per second and the share of the model that sits in
GPU memory (anything under 100% spills into slower system RAM), and saves every answer to
`data/bench-<timestamp>.md` so you can rate the Hungarian quality by hand. Put the winner in
`JARVIS_OLLAMA_MODEL`. Note: the first request after start loads the model and can take a while.

**Thinking models.** Some models reason before they answer. That is slow (tens of seconds) and the
reasoning must never be shown or spoken. The benchmark measures the time until the *real* answer
starts and has a `reasoning leaked` column: anything other than `no` means the model writes its
reasoning into the answer even with `JARVIS_OLLAMA_THINK=false` (typically a thinking-only edition
such as Qwen3-4B-Thinking-2507). The backend removes leaked reasoning from the reply and the
history and logs a warning, but the model still spends the time, so prefer a non-thinking edition
(for Qwen3-4B look for an `instruct` tag at https://ollama.com/library/qwen3/tags) or a hybrid
model like `qwen3:8b` with `JARVIS_OLLAMA_THINK=false`. Streamed `assistant_delta` events may still
contain the reasoning of such a model; only the final `assistant_message` is clean.

## Frontend: install, test, run
```bash
cd frontend
node --version               # expect v20.19+ or v22.12+
npm ci                       # reads frontend/.npmrc; expect: added 104 packages
npm test                     # expect: 79 passed | 9 skipped (the live e2e file needs a backend)
npm run build                # type-checks (tsc) then builds into frontend/dist
npm run dev                  # http://127.0.0.1:1420
```
`scripts\dev-frontend.ps1` runs `npm ci` when needed and starts the dev server.

**Using the chat UI.** Start the backend (`python -m app.serve`) and the frontend (`npm run dev`),
then open http://127.0.0.1:1420. The status pill (top right) shows the connection (`CONNECTING`,
`RECONNECTING`) or the assistant state (`IDLE`, `THINKING`). Type a message and press Enter
(Shift+Enter is a new line); the answer streams in word by word. The square button stops a running
answer and keeps what was generated so far, marked "(megszakítva)". "Új beszélgetés" starts a
fresh conversation. If Ollama is down or the model is missing, a red banner says exactly what to
run. If the backend restarts, the UI reconnects by itself (0.5 s, doubling up to 10 s).

**Backend address.** The UI talks to `http://127.0.0.1:8000`. To change it, create
`frontend/.env.local` with `VITE_BACKEND_URL=http://127.0.0.1:9000` (and add the same host to
`ws://`/`http://` in the CSP in `src-tauri/tauri.conf.json` for the desktop build).

**Why `.npmrc`?** npm 10 crashes ("Cannot read properties of null (reading 'edgesOut')") while
resolving Vitest's optional browser-runner peer packages, which we do not use. `frontend/.npmrc`
sets `legacy-peer-deps=true`; every peer we really need (`vite`, `react`) is an explicit dependency.

**Live end-to-end test (optional).** With a backend running whose Ollama is reachable:
`JARVIS_E2E_URL=http://127.0.0.1:8000 npx vitest run e2e` exercises the real client, WebSocket and
reducer (needs Node 22+ for the global `WebSocket`). It was verified against a stand-in Ollama
server; it asserts specific fake answers, so against a real model only the health/CORS/422 checks
are meaningful.

### Desktop window (Tauri)
One-time setup: install Rust (https://rustup.rs) and the Visual Studio Build Tools with the
"Desktop development with C++" workload. Then:
```bash
cd frontend
npm run tauri dev            # first build downloads and compiles crates: several minutes
```
Expected: a 1280x820 window titled J.A.R.V.I.S. showing the same UI (start the backend first).
After the first successful build, commit `frontend/src-tauri/Cargo.lock`. The desktop webview
talks to the backend from the origin `http://tauri.localhost` on Windows (`tauri://localhost` on
macOS/Linux); both are in `JARVIS_CORS_ORIGINS`. `npm run tauri build` produces an installer.
The Rust side is intentionally tiny and the webview has only the `core:default` permissions:
files, apps and shell are reached solely through the Python backend's policy engine.

## Configuration (`backend/.env`, see `backend/.env.example`)
| Variable | Default | Meaning |
|---|---|---|
| `JARVIS_APP_NAME` | `J.A.R.V.I.S.` | Display name |
| `JARVIS_ENV` | `development` | Environment label |
| `JARVIS_HOST` | `127.0.0.1` | Bind address used by `python -m app.serve`, which refuses anything that is not loopback. |
| `JARVIS_PORT` | `8000` | Port used by `python -m app.serve`, which refuses to start if it is already taken. |
| `JARVIS_CORS_ORIGINS` | `http://localhost:1420,http://127.0.0.1:1420,tauri://localhost,http://tauri.localhost` | Comma-separated browser origins allowed to call the HTTP API. `*` is refused. |
| `JARVIS_OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Ollama server |
| `JARVIS_OLLAMA_ALLOW_REMOTE` | `false` | The backend refuses a non-loopback Ollama URL unless this is `true`, so prompts cannot leave the computer by accident. |
| `JARVIS_OLLAMA_MODEL` | `qwen3:4b-instruct-2507-q4_K_M` | Model used for chat (the benchmark winner on an RTX 4050 6 GB); compare others with `python -m app.bench` |
| `JARVIS_OLLAMA_THINK` | `false` | `true`, `false`, `default` (model decides) or a model level such as `low`. `false` gives the fastest answers on hybrid models; thinking-only models ignore it (see Thinking models). |
| `JARVIS_OLLAMA_NUM_CTX` | `4096` | Context window in tokens (minimum 512). More context needs more GPU memory. |
| `JARVIS_OLLAMA_KEEP_ALIVE` | `10m` | How long Ollama keeps the model loaded after the last request |
| `JARVIS_OLLAMA_TEMPERATURE` | empty | Sampling override (0-2). Empty uses the model's own default. |
| `JARVIS_OLLAMA_TOP_P` | empty | Sampling override (above 0, up to 1). Empty = model default. |
| `JARVIS_OLLAMA_TOP_K` | empty | Sampling override (1 or more). Empty = model default. |
| `JARVIS_OLLAMA_REPEAT_PENALTY` | empty | Sampling override (0.5-2). Empty = model default. |
| `JARVIS_OLLAMA_TIMEOUT_SECONDS` | `120` | Longest silence from Ollama before a request fails (minimum 5) |
| `JARVIS_CONTEXT_MAX_MESSAGES` | `20` | Messages remembered per conversation (minimum 2) |
| `JARVIS_CONTEXT_MAX_CHARS` | `6000` | Characters of history sent to the model, and the longest message accepted (minimum 500) |
| `JARVIS_DATABASE_PATH` | `./data/jarvis.sqlite3` | SQLite file (git-ignored). A relative path is resolved against `backend/`. |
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
- Conversation text is never written to logs (only lengths and token counts). The assistant has no tools yet and says so.
- Backend binds to loopback only. The approval broker fails closed until its UI flow exists.
- **Known gaps** (tracked as strict `xfail` tests, fixed in M3): the executor does not yet fail
  closed on unknown policy values or audit outages, tool arguments do not yet reject extra fields,
  and `/ws` and `POST /api/cancel` do not yet check Origin or require a session token. Do not add
  privileged tools before M3.

Read `CLAUDE_HANDOFF.md`, `docs/SECURITY.md` and `docs/ROADMAP.md` before changing anything.
