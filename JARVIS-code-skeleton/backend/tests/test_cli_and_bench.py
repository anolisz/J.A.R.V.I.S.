from app.bench import ModelResult, RunResult, benchmark_model, format_report, format_summary, median
from app.brain.context_manager import ContextManager
from app.brain.errors import LLMUnavailableError
from app.brain.llm_client import ChatChunk, ChatStats
from app.brain.orchestrator import Orchestrator
from app.cli import ConsoleEvents, run_chat_loop
from tests.helpers import FakeLLM


class _Health:
    status, model, detail = "available", "fake", None


class _LLMStub:
    async def health(self):
        return _Health()


async def _run(lines, llm):
    out: list[str] = []
    orchestrator = Orchestrator(llm, ContextManager(), ConsoleEvents(out.append))
    queue = iter(lines)

    async def read_line(prompt):
        try:
            return next(queue)
        except StopIteration:
            raise EOFError from None

    await run_chat_loop(orchestrator, _LLMStub(), read_line, out.append)
    return "".join(out)


async def test_cli_streams_answer_and_reuses_conversation():
    llm = FakeLLM("Szia", "!")
    text = await _run(["Helló", "", "újra", "/exit", "ignored"], llm)
    assert text.count("Jarvis> Szia!") == 2
    assert [m["role"] for m in llm.calls[1]] == ["system", "user", "assistant", "user"]


async def test_cli_reset_starts_a_new_conversation():
    llm = FakeLLM("ok")
    await _run(["egy", "/reset", "kettő"], llm)
    assert [m["role"] for m in llm.calls[1]] == ["system", "user"]


async def test_cli_prints_errors_and_keeps_running():
    llm = FakeLLM(LLMUnavailableError("Ollama is down"))
    text = await _run(["Helló", "/health"], llm)
    assert "[llm_unavailable] Ollama is down" in text and "available: fake" in text


# ---- benchmark ----------------------------------------------------------------------------
class _BenchClient:
    model = "m:1b"

    def __init__(self, installed):
        self.installed, self.prompts_seen = installed, 0

    async def installed_models(self):
        return self.installed

    async def chat(self, messages):
        return "warm"

    async def chat_stream(self, messages):
        self.prompts_seen += 1
        yield ChatChunk(text="Szia ")
        yield ChatChunk(text="világ")
        yield ChatChunk(done=True, stats=ChatStats(completion_tokens=20, eval_ms=1000))

    async def running_models(self):
        return [{"model": "m:1b", "size": 1000, "size_vram": 750}, {"model": "other", "size": 1}]


async def test_benchmark_collects_timing_speed_and_gpu_share():
    result = await benchmark_model(_BenchClient(["m:1b"]), ["p1", "p2"], runs=2)
    assert result.error is None and len(result.runs) == 4
    assert result.runs[0].answer == "Szia világ" and result.runs[0].tokens_per_s == 20
    assert result.gpu_percent == 75


async def test_benchmark_skips_models_that_are_not_installed():
    result = await benchmark_model(_BenchClient(["x:1b"]), ["p"], runs=1)
    assert "ollama pull m:1b" in result.error and result.runs == []


def test_report_formatting():
    ok = ModelResult("m:1b", [RunResult("p", "válasz", 0.5, 2.0, 30.0)], gpu_percent=100)
    bad = ModelResult("x", error="not installed")
    summary = format_summary([ok, bad])
    assert "| m:1b | 1 | 0.50 | 0.50 | 2.00 | 30.00 | 100% | no |" in summary
    assert "not installed" in summary
    assert "válasz" in format_report([ok], "num_ctx=4096") and median([]) is None


class _ThinkingBenchClient(_BenchClient):
    async def chat_stream(self, messages):
        yield ChatChunk(text="Okay, the user greets me. ")
        yield ChatChunk(text="</think>")
        yield ChatChunk(text="Szia!")
        yield ChatChunk(done=True, stats=ChatStats(completion_tokens=20, eval_ms=1000))


async def test_benchmark_flags_leaked_reasoning_and_times_the_real_answer():
    result = await benchmark_model(_ThinkingBenchClient(["m:1b"]), ["p"], runs=1)
    run = result.runs[0]
    assert run.reasoning_leaked is True
    assert run.first_answer_s <= run.total_s
    assert "YES 1/1" in format_summary([result])
    report = format_report([result], "x")
    assert "Reasoning leaked" in report and "Okay, the user greets me" not in report
