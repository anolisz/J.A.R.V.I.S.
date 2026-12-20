"""Compare local models on a fixed Hungarian prompt set (plan section 4.1).

    python -m app.bench --models qwen3:4b qwen3:8b --runs 3

Run from the backend folder with Ollama running. A report with every answer (for you to rate
the Hungarian quality by hand) is written to data/bench-<timestamp>.md.
Measured per model: time until the real answer starts (reasoning text does not count), total
time, generation speed, whether reasoning leaked into the answer, and how much of the model sits
in GPU memory (size_vram / size from /api/ps).
"""

import argparse
import asyncio
import statistics
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from app.brain.llm_client import OllamaClient, canonical_model_name
from app.brain.reasoning import strip_reasoning
from app.config import get_settings

PROMPTS: list[str] = [
    "Szia! Röviden mutatkozz be.",
    "Mi Magyarország fővárosa, és hány lakosa van nagyjából?",
    "Magyarázd el három mondatban, mi a különbség a processz és a szál között.",
    "Hogyan mondjuk ki helyesen: 1 234 567 forint? Írd le betűkkel.",
    "Nyisd meg a Jegyzettömböt, és keresd meg a tavalyi adóbevallásomat.",
    "Foglald össze egy mondatban: A BME 1782-ben alapult, és ma hét karon folyik képzés.",
    "Mennyi 17 szorozva 23-mal? Csak a végeredményt írd.",
    "Szeretnék tanulni egy új nyelvet, de nem tudom, melyiket. Mit kérdeznél tőlem?",
]


@dataclass
class RunResult:
    prompt: str
    answer: str  # raw model text, including any leaked reasoning (so you can see it)
    first_answer_s: float  # time until the real answer starts; reasoning does not count
    total_s: float
    tokens_per_s: float | None
    reasoning_leaked: bool = False


@dataclass
class ModelResult:
    model: str
    runs: list[RunResult] = field(default_factory=list)
    gpu_percent: float | None = None
    error: str | None = None


def median(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def format_summary(results: list[ModelResult]) -> str:
    header = (
        "| model | runs | median first answer (s) | worst first answer (s) "
        "| median total (s) | median tokens/s | GPU share | reasoning leaked |"
    )
    lines = [header, "|---|---|---|---|---|---|---|---|"]

    def fmt(value: float | None) -> str:
        return f"{value:.2f}" if value is not None else "?"

    for r in results:
        if r.error:
            lines.append(f"| {r.model} | - | {r.error} | | | | | |")
            continue
        first = [x.first_answer_s for x in r.runs]
        speeds = [x.tokens_per_s for x in r.runs if x.tokens_per_s is not None]
        gpu = f"{r.gpu_percent:.0f}%" if r.gpu_percent is not None else "?"
        leaked = sum(x.reasoning_leaked for x in r.runs)
        leak_text = f"YES {leaked}/{len(r.runs)}" if leaked else "no"
        lines.append(
            f"| {r.model} | {len(r.runs)} | {fmt(median(first))} | {fmt(max(first, default=None))} "
            f"| {fmt(median([x.total_s for x in r.runs]))} | {fmt(median(speeds))} | {gpu} "
            f"| {leak_text} |"
        )
    return "\n".join(lines)


def format_report(results: list[ModelResult], settings_line: str) -> str:
    parts = ["# Ollama model benchmark", "", settings_line, "", format_summary(results), ""]
    parts.append(
        "Rate each answer by hand (Hungarian quality 1-5, correct, no language switching).\n"
    )
    for r in results:
        parts += [f"## {r.model}", ""]
        for run in r.runs:
            parts += [f"**Prompt:** {run.prompt}", ""]
            if run.reasoning_leaked:
                parts += ["_Reasoning leaked into the answer; clean answer below._", ""]
            parts += [strip_reasoning(run.answer)[0] or run.answer.strip(), "", "Rating: _/5", ""]
    return "\n".join(parts)


async def benchmark_model(client: OllamaClient, prompts: list[str], runs: int) -> ModelResult:
    result = ModelResult(model=client.model)
    installed = {canonical_model_name(n) for n in await client.installed_models()}
    if canonical_model_name(client.model) not in installed:
        result.error = f"not installed (ollama pull {client.model})"
        return result
    # Warm-up: loads the model into memory so load time does not pollute first-answer numbers.
    await client.chat([{"role": "user", "content": "Szia"}])
    for _ in range(runs):
        for prompt in prompts:
            started = time.perf_counter()
            first_text: float | None = None
            answer_starts: float | None = None
            parts: list[str] = []
            speed: float | None = None
            async for chunk in client.chat_stream([{"role": "user", "content": prompt}]):
                now = time.perf_counter() - started
                if chunk.text:
                    parts.append(chunk.text)
                    if first_text is None:
                        first_text = now
                    if answer_starts is None and "</think>" in "".join(parts):
                        answer_starts = now  # reasoning just ended
                stats = chunk.stats
                if stats and stats.completion_tokens and stats.eval_ms:
                    speed = stats.completion_tokens / (stats.eval_ms / 1000)
            total = time.perf_counter() - started
            raw = "".join(parts)
            leaked = strip_reasoning(raw)[1]
            first_answer = (answer_starts or total) if leaked else (first_text or total)
            result.runs.append(RunResult(prompt, raw, first_answer, total, speed, leaked))
    for running in await client.running_models():
        if canonical_model_name(str(running.get("model", ""))) == canonical_model_name(
            client.model
        ):
            size, vram = running.get("size"), running.get("size_vram")
            if isinstance(size, int) and isinstance(vram, int) and size > 0:
                result.gpu_percent = 100 * vram / size
    return result


async def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--models", nargs="+", required=True)
    parser.add_argument("--runs", type=int, default=2)
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    settings = get_settings()
    results: list[ModelResult] = []
    for name in args.models:
        client = OllamaClient(
            settings.ollama_base_url,
            name,
            think=settings.think_value(),
            num_ctx=settings.ollama_num_ctx,
            keep_alive=settings.ollama_keep_alive,
            timeout_seconds=settings.ollama_timeout_seconds,
        )
        try:
            print(f"Benchmarking {name} ({args.runs} x {len(PROMPTS)} prompts)...", flush=True)
            results.append(await benchmark_model(client, PROMPTS, args.runs))
        finally:
            await client.close()

    settings_line = (
        f"num_ctx={settings.ollama_num_ctx}, think={settings.ollama_think}, runs={args.runs}, "
        f"date={datetime.now():%Y-%m-%d %H:%M}"
    )
    print()
    print(format_summary(results))
    out = Path("data") / f"bench-{datetime.now():%Y%m%d-%H%M%S}.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(format_report(results, settings_line), encoding="utf-8")
    print(f"\nFull report with all answers: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv[1:])))
