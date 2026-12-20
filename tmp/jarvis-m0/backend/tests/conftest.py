import pytest


@pytest.fixture(autouse=True)
def _isolate_jarvis_env(monkeypatch):
    """Tests must not depend on the developer's shell or .env: drop JARVIS_* variables."""
    import os

    for key in list(os.environ):
        if key.startswith("JARVIS_"):
            monkeypatch.delenv(key)
