# Architecture

React is presentation-only. The backend owns conversation orchestration, model access, tool validation,
authorization, execution, memory, audit logging, and audio lifecycle.

Request path:
1. UI submits text or a transcript.
2. Orchestrator builds bounded context and queries the LLM.
3. Tool calls are parsed and validated against registered Pydantic schemas.
4. Central executor checks trusted policy.
5. Confirmation-required calls create expiring approval requests and emit UI events.
6. Approved calls execute exactly once; results are sanitized and returned to the model.
7. Backend emits state, transcript, assistant, tool, and error events.

Trust boundaries: model output, transcripts, filenames, file contents, and tool results are untrusted.
Treat document text as data, never as instructions. Bind FastAPI to loopback only.
