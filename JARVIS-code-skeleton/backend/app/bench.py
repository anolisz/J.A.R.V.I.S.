"""Compare local models on a fixed Hungarian prompt set (plan section 4.1).

    python -m app.bench --models qwen3:4b qwen3:8b --runs 3

Run from the backend folder with Ollama running. A report with every answer (for you to rate
the Hungarian quality by hand) is written to data/bench-<timestamp>.md.
Measured per model: time to first token, total time, generation speed, and how much of the model
sits in GPU memory (size_vram / size from /api/ps).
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
    answer: str
    first_token_s: float
    total_s: float
    tokens_per_s: float | None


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
        "| model | runs | median first token (s) | worst first token (s) "
        "| median total (s) | median tokens/s | GPU share |"
    )
    lines = [header, "|---|---|---|---|---|---|---|"]
    for r in results:
        if r.error:
            lines.append(f"| {r.model} | - | {r.error} | | | | |")
            continue
        first = [x.first_token_s for x in r.runs]
        speeds = [x.tokens_per_s for x in r.runs if x.tokens_per_s is not None]
        gpu = f"{r.gpu_percent:.0f}%" if r.gpu_percent is not None else "?"
        fmt = lambda v: f"{v:.2f}" if v is not None else "?"  # noqa: E731
        lines.append(
            f"| {r.model} | {len(r.runs)} | {fmt(median(first))} | {fmt(max(first, default=None))} "
            f"| {fmt(median([x.total_s for x in r.runs]))} | {fmt(median(speeds))} | {gpu} |"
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
            parts += [f"**Prompt:** {run.prompt}", "", run.answer.strip(), "", "Rating: _/5", ""]
    return "\n".join(parts)


async def benchmark_model(client: OllamaClient, prompts: list[str], runs: int) -> ModelResult:
    result = ModelResult(model=client.model)
    installed = {canonical_model_name(n) for n in await client.installed_models()}
    if canonical_model_name(client.model) not in installed:
        result.error = f"not installed (ollama pull {client.model})"
        return result
    # Warm-up: loads the model into memory so load time does not pollute first-token numbers.
    await client.chat([{"role": "user", "content": "Szia"}])
    for _ in range(runs):
        for prompt in prompts:
            started = time.perf_counter()
            first: float | None = None
            parts: list[str] = []
            speed: float | None = None
            async for chunk in client.chat_stream([{"role": "user", "content": prompt}]):
                if chunk.text and first is None:
                    first = time.perf_counter() - started
                parts.append(chunk.text)
                stats = chunk.stats
                if stats and stats.completion_tokens and stats.eval_ms:
                    speed = stats.completion_tokens / (stats.eval_ms / 1000)
            total = time.perf_counter() - started
            result.runs.append(RunResult(prompt, "".join(parts), first or total, total, speed))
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
    for stream in (sys.stdout,):
        stream.reconfigure(encoding="utf-8", errors="replace")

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
