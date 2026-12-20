import re

_COMPLETE_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL)


def strip_reasoning(text: str) -> tuple[str, bool]:
    """Remove chain-of-thought a model wrote into its answer. Returns (clean text, found).

    Ollama normally moves reasoning into a separate `thinking` field, but thinking-only models
    run with `think: false` leak it into the content. Three shapes are handled:
    a complete <think>...</think> block, a lone </think> (the opening tag was part of the
    prompt, as in Qwen3-Thinking-2507), and an unterminated <think> (cut off mid-thought).
    """
    if "<think>" not in text and "</think>" not in text:
        return text, False
    cleaned = _COMPLETE_BLOCK.sub("", text)
    if "</think>" in cleaned:
        cleaned = cleaned.rsplit("</think>", 1)[1]
    if "<think>" in cleaned:
        cleaned = cleaned.split("<think>", 1)[0]
    return cleaned.strip(), True
