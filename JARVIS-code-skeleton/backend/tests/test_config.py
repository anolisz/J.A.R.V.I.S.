from pathlib import Path

import pytest

from app.config import Settings


def test_defaults_are_loopback_only():
    settings = Settings(_env_file=None)
    assert settings.host == "127.0.0.1"
    assert settings.ollama_base_url.startswith("http://127.0.0.1")


def test_no_file_roots_by_default():
    assert Settings(_env_file=None).file_roots() == []


def test_file_roots_split_resolve_and_skip_blanks(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    settings = Settings(_env_file=None, allowed_file_roots=f"{a};; {b} ;")
    assert settings.file_roots() == [a.resolve(), b.resolve()]


def test_environment_variables_override_defaults(monkeypatch):
    monkeypatch.setenv("JARVIS_PORT", "8123")
    monkeypatch.setenv("JARVIS_OLLAMA_MODEL", "qwen3:4b")
    settings = Settings(_env_file=None)
    assert (settings.port, settings.ollama_model) == (8123, "qwen3:4b")


def test_database_path_is_a_path():
    assert isinstance(Settings(_env_file=None).database_path, Path)


def test_cors_origin_list_trims_and_skips_blanks():
    settings = Settings(_env_file=None, cors_origins=" http://a.test , ,http://b.test ")
    assert settings.cors_origin_list() == ["http://a.test", "http://b.test"]


def test_relative_file_root_is_refused():
    with pytest.raises(ValueError, match="not absolute"):
        Settings(_env_file=None, allowed_file_roots="docs").file_roots()


@pytest.mark.parametrize(
    "url", ["http://127.0.0.1:11434", "http://localhost:11434", "http://[::1]:11434"]
)
def test_loopback_ollama_urls_are_accepted(url):
    assert Settings(_env_file=None, ollama_base_url=url).ollama_base_url == url


@pytest.mark.parametrize("url", ["http://192.168.1.20:11434", "https://ollama.example.com"])
def test_remote_ollama_is_refused_unless_explicitly_allowed(url):
    with pytest.raises(ValueError, match="non-local host"):
        Settings(_env_file=None, ollama_base_url=url)
    assert Settings(_env_file=None, ollama_base_url=url, ollama_allow_remote=True)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("false", False), ("TRUE", True), (" default ", None), ("low", "low")],
)
def test_think_value_mapping(raw, expected):
    assert Settings(_env_file=None, ollama_think=raw).think_value() == expected


def test_empty_think_setting_is_refused():
    with pytest.raises(ValueError):
        Settings(_env_file=None, ollama_think="  ")


def test_context_limits_have_sane_minimums():
    with pytest.raises(ValueError):
        Settings(_env_file=None, context_max_chars=10)
    with pytest.raises(ValueError):
        Settings(_env_file=None, ollama_num_ctx=100)


def test_sampling_overrides_default_to_unset():
    settings = Settings(_env_file=None)
    assert (settings.ollama_temperature, settings.ollama_top_p) == (None, None)
    assert (settings.ollama_top_k, settings.ollama_repeat_penalty) == (None, None)


def test_empty_values_in_env_file_and_environment_mean_unset(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "JARVIS_OLLAMA_TEMPERATURE=\nJARVIS_OLLAMA_TOP_K=\nJARVIS_OLLAMA_MODEL=m:1\n"
    )
    monkeypatch.setenv("JARVIS_OLLAMA_TOP_P", "")
    settings = Settings(_env_file=env_file)
    assert settings.ollama_temperature is None and settings.ollama_top_k is None
    assert settings.ollama_top_p is None and settings.ollama_model == "m:1"


@pytest.mark.parametrize(
    "bad",
    [
        {"ollama_temperature": 3},
        {"ollama_top_p": 0},
        {"ollama_top_k": 0},
        {"ollama_repeat_penalty": 5},
    ],
)
def test_sampling_ranges_are_validated(bad):
    with pytest.raises(ValueError):
        Settings(_env_file=None, **bad)


def test_default_model_is_the_benchmarked_instruct_edition():
    assert Settings(_env_file=None).ollama_model == "qwen3:4b-instruct-2507-q4_K_M"


def test_env_file_and_database_are_anchored_to_the_backend_folder(tmp_path, monkeypatch):
    from app.config import BACKEND_DIR, ENV_FILE

    monkeypatch.chdir(tmp_path)  # starting the server from somewhere else must not matter
    assert ENV_FILE == BACKEND_DIR / ".env" and (BACKEND_DIR / "app").is_dir()
    assert Settings(_env_file=None).database_path == BACKEND_DIR / "data" / "jarvis.sqlite3"


def test_absolute_database_path_is_kept(tmp_path):
    target = tmp_path / "x.sqlite3"
    assert Settings(_env_file=None, database_path=target).database_path == target


def test_windows_webview_origin_is_allowed_by_default():
    assert "http://tauri.localhost" in Settings(_env_file=None).cors_origin_list()
