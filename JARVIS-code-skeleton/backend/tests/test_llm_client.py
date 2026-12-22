import json

import httpx
import pytest

from app.brain.errors import (
    LLMRepetitionError,
    LLMResponseError,
    LLMTimeoutError,
    LLMUnavailableError,
    ModelNotInstalledError,
)
from tests.helpers import ndjson, ollama_client

MESSAGES = [{"role": "user", "content": "Szia"}]
DONE = {"done": True, "prompt_eval_count": 5, "eval_count": 10, "eval_duration": 2_000_000_000}


def _tags(*names):
    return httpx.Response(200, json={"models": [{"name": n, "model": n} for n in names]})


async def _collect(client):
    return [chunk async for chunk in client.chat_stream(MESSAGES)]


# ---- health -------------------------------------------------------------------------------
async def test_health_available_and_default_tag_is_normalised():
    client = ollama_client(lambda r: _tags("qwen3:8b", "llama3.2:latest"), model="llama3.2")
    health = await client.health()
    assert health.status == "available" and health.model_installed is True
    await client.close()


async def test_health_model_missing_gives_pull_hint():
    client = ollama_client(lambda r: _tags("llama3.2:latest"))
    health = await client.health()
    assert health.status == "model_missing" and health.model_installed is False
    assert "ollama pull qwen3:8b" in health.detail


async def test_health_unavailable_when_server_down():
    def down(request):
        raise httpx.ConnectError("refused")

    health = await ollama_client(down).health()
    assert health.status == "unavailable" and health.model_installed is None


async def test_health_unavailable_on_garbage_response():
    health = await ollama_client(lambda r: httpx.Response(200, text="<html>")).health()
    assert health.status == "unavailable"


# ---- request body -------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("think", "expected"), [(False, False), (True, True), ("low", "low"), (None, "ABSENT")]
)
async def test_request_body(think, expected):
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content), path=request.url.path)
        return httpx.Response(200, content=ndjson(DONE))

    await _collect(ollama_client(handler, think=think, num_ctx=2048, keep_alive="5m"))
    assert seen["path"] == "/api/chat" and seen["stream"] is True
    assert seen["model"] == "qwen3:8b" and seen["messages"] == MESSAGES
    assert seen["options"] == {"num_ctx": 2048} and seen["keep_alive"] == "5m"
    assert seen.get("think", "ABSENT") == expected


# ---- streaming ----------------------------------------------------------------------------
async def test_stream_yields_content_and_ignores_thinking():
    body = ndjson(
        {"message": {"role": "assistant", "thinking": "hmm"}, "done": False},
        {"message": {"role": "assistant", "content": "Szia"}, "done": False},
        {"message": {"role": "assistant", "content": " Világ!"}, "done": False},
        DONE,
    )
    chunks = await _collect(ollama_client(lambda r: httpx.Response(200, content=body)))
    assert "".join(c.text for c in chunks) == "Szia Világ!"
    assert chunks[-1].done and chunks[-1].stats.completion_tokens == 10
    assert chunks[-1].stats.eval_ms == 2000


async def test_stream_handles_lines_split_across_network_chunks():
    line = json.dumps({"message": {"content": "árvíztűrő"}, "done": False}).encode() + b"\n"

    async def body():
        yield line[:15]
        yield line[15:]
        yield ndjson(DONE)

    chunks = await _collect(ollama_client(lambda r: httpx.Response(200, content=body())))
    assert chunks[0].text == "árvíztűrő"


async def test_chat_helper_joins_text():
    body = ndjson({"message": {"content": "a"}}, {"message": {"content": "b"}}, DONE)
    client = ollama_client(lambda r: httpx.Response(200, content=body))
    assert await client.chat(MESSAGES) == "ab"


class _RecordingStream(httpx.AsyncByteStream):
    def __init__(self, parts):
        self.parts, self.closed = parts, False

    async def __aiter__(self):
        for part in self.parts:
            yield part

    async def aclose(self):
        self.closed = True


async def test_closing_the_generator_closes_the_http_response():
    """Closing the HTTP response is what makes Ollama stop generating."""
    stream = _RecordingStream(
        [
            ndjson({"message": {"content": "a"}, "done": False}),
            ndjson({"message": {"content": "b"}, "done": False}),
            ndjson(DONE),
        ]
    )
    client = ollama_client(lambda r: httpx.Response(200, stream=stream))
    chunks = client.chat_stream(MESSAGES)
    assert (await anext(chunks)).text == "a"
    assert stream.closed is False
    await chunks.aclose()
    assert stream.closed is True


# ---- errors -------------------------------------------------------------------------------
async def test_missing_model_404_maps_to_pull_hint():
    resp = httpx.Response(404, json={"error": "model 'qwen3:8b' not found"})
    with pytest.raises(ModelNotInstalledError, match="ollama pull qwen3:8b"):
        await _collect(ollama_client(lambda r: resp))


async def test_server_error_maps_to_response_error():
    resp = httpx.Response(500, json={"error": "llama runner crashed"})
    with pytest.raises(LLMResponseError, match="llama runner crashed"):
        await _collect(ollama_client(lambda r: resp))


async def test_think_error_includes_hint():
    resp = httpx.Response(400, json={"error": '"x" does not support thinking'})
    with pytest.raises(LLMResponseError, match="JARVIS_OLLAMA_THINK=default"):
        await _collect(ollama_client(lambda r: resp))


async def test_error_in_the_middle_of_a_stream():
    body = ndjson({"message": {"content": "a"}, "done": False}, {"error": "out of memory"})
    with pytest.raises(LLMResponseError, match="out of memory"):
        await _collect(ollama_client(lambda r: httpx.Response(200, content=body)))


async def test_stream_that_ends_without_done_is_an_error():
    body = ndjson({"message": {"content": "a"}, "done": False})
    with pytest.raises(LLMResponseError, match="before finishing"):
        await _collect(ollama_client(lambda r: httpx.Response(200, content=body)))


async def test_invalid_json_line_is_an_error():
    with pytest.raises(LLMResponseError, match="not valid JSON"):
        await _collect(ollama_client(lambda r: httpx.Response(200, content=b"oops\n")))


async def test_connection_refused_maps_to_unavailable():
    def down(request):
        raise httpx.ConnectError("refused")

    with pytest.raises(LLMUnavailableError):
        await _collect(ollama_client(down))


async def test_timeout_maps_to_timeout_error():
    def slow(request):
        raise httpx.ReadTimeout("slow")

    with pytest.raises(LLMTimeoutError):
        await _collect(ollama_client(slow))


async def test_running_models_tolerates_failure():
    def down(request):
        raise httpx.ConnectError("refused")

    assert await ollama_client(down).running_models() == []


async def test_repetition_abort_gets_its_own_error():
    resp = httpx.Response(500, json={"error": "prediction aborted, token repeat limit reached"})
    with pytest.raises(LLMRepetitionError, match="stuck repeating"):
        await _collect(ollama_client(lambda r: resp))


async def test_repetition_abort_in_the_middle_of_a_stream():
    body = ndjson(
        {"message": {"content": "ha"}, "done": False},
        {"error": "prediction aborted, token repeat limit reached"},
    )
    with pytest.raises(LLMRepetitionError):
        await _collect(ollama_client(lambda r: httpx.Response(200, content=body)))


async def test_sampling_options_are_sent_next_to_num_ctx():
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content))
        return httpx.Response(200, content=ndjson(DONE))

    await _collect(ollama_client(handler, num_ctx=2048, options={"temperature": 0.7, "top_k": 20}))
    assert seen["options"] == {"num_ctx": 2048, "temperature": 0.7, "top_k": 20}


def test_from_settings_includes_only_configured_sampling_values():
    from app.brain.llm_client import OllamaClient
    from app.config import Settings

    plain = OllamaClient.from_settings(Settings(_env_file=None))
    assert (
        plain.options == {}
        and plain.model == "qwen3:4b-instruct-2507-q4_K_M"
        and plain.think is False
    )
    tuned = OllamaClient.from_settings(
        Settings(_env_file=None, ollama_temperature=0.5, ollama_top_k=20), model="x:1b"
    )
    assert tuned.options == {"temperature": 0.5, "top_k": 20} and tuned.model == "x:1b"
