# Claude Handoff Instructions

I will provide this repository and `JARVIS_Implementation_Plan.docx`.

Act as a senior software architect and implement this project incrementally.

## First action
1. Inspect every repository file and the supplied implementation plan.
2. Summarize the architecture and current scaffold.
3. Identify broken assumptions, version issues, missing modules, and security gaps.
4. Propose a milestone plan.
5. Do not start implementation until I approve the first milestone.

## Rules
- Preserve the Python FastAPI backend and Tauri 2 + React + TypeScript frontend.
- Ollama is the local LLM runtime; SQLite is the initial persistence layer.
- Implement text-only Ollama chat before microphone/audio features.
- Keep module boundaries and use type hints, Pydantic validation, dependency injection, and tests.
- Implement one milestone at a time. State files to change and acceptance criteria before coding.
- Run tests and report exact commands/results. Never claim tests pass without running them.
- Every tool call must pass through the central registry, schema validation, policy engine, approval broker, and executor.
- Never let the model set its own permission level or execute arbitrary shell commands.
- Restrict filesystem access to configured roots; test traversal and symlink cases.
- Fail closed on unknown tools, invalid arguments, expired approvals, and unavailable security services.
- High-risk operations require visible, session-bound approval. Voice recognition alone is not authorization.
- Bind backend to localhost. Add origin/authentication protections before privileged integrations.
- Do not log secrets, raw audio, or full private document contents.
- Avoid unnecessary dependencies; explain each new dependency.
- Keep README and `.env.example` synchronized.

I am a BME computer science student. Explain important engineering decisions clearly, and give exact paths, commands, and expected results.
