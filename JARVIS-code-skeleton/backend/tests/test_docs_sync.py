"""Handoff rule: keep README and .env.example synchronized with the real settings."""

import re
from pathlib import Path

from app.config import Settings

BACKEND = Path(__file__).resolve().parents[1]
README = BACKEND.parent / "README.md"


def _env_example_keys() -> set[str]:
    text = (BACKEND / ".env.example").read_text(encoding="utf-8")
    return set(re.findall(r"^(JARVIS_[A-Z0-9_]+)=", text, flags=re.MULTILINE))


def _settings_keys() -> set[str]:
    return {f"JARVIS_{name.upper()}" for name in Settings.model_fields}


def test_env_example_matches_settings_exactly():
    assert _env_example_keys() == _settings_keys()


def test_readme_documents_every_setting():
    readme = README.read_text(encoding="utf-8")
    missing = sorted(key for key in _settings_keys() if key not in readme)
    assert not missing, f"README.md does not mention: {missing}"
