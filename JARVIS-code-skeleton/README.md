# J.A.R.V.I.S. Code Skeleton

A modular starter repository for a local-first, Hungarian-speaking desktop assistant. It is a
scaffold, not a finished assistant: search for `TODO(JARVIS)`. Work is split into milestones
(see [docs/ROADMAP.md](docs/ROADMAP.md)); **current state: M1 (text chat with Ollama)**.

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
| Rust + MSVC build tools + WebView2 | Tauri desktop shell (from M2) | `rustc --version` |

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
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
**Git Bash** differs only in two lines: activate with `source .venv/Scripts/activate` and copy
with `cp .env.example .env`. Always run these from `backend/`: `.env` and `./data/` are resolved
relative to it. If `Activate.ps1` is blocked: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
`scripts\dev-backend.ps1` does the setup and run steps in PowerShell.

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
| `JARVIS_OLLAMA_ALLOW_REMOTE` | `false` | The backend refuses a non-loopback Ollama URL unless this is `true`, so prompts cannot leave the computer by accident. |
| `JARVIS_OLLAMA_MODEL` | `qwen3:8b` | Model used for chat; choose it with `python -m app.bench` |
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
- Conversation text is never written to logs (only lengths and token counts). The assistant has no tools yet and says so.
- Backend binds to loopback only. The approval broker fails closed until its UI flow exists.
- **Known gaps** (tracked as strict `xfail` tests, fixed in M3): the executor does not yet fail
  closed on unknown policy values or audit outages, tool arguments do not yet reject extra fields,
  and `/ws` and `POST /api/cancel` do not yet check Origin or require a session token. Do not add
  privileged tools before M3.

Read `CLAUDE_HANDOFF.md`, `docs/SECURITY.md` and `docs/ROADMAP.md` before changing anything.
