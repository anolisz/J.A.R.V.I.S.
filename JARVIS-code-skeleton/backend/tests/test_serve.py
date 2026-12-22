import socket

import pytest

from app.config import Settings
from app.main import describe_settings
from app.serve import port_in_use, preflight


@pytest.fixture
def listening_socket():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen()
    yield sock
    sock.close()


def test_port_in_use_detects_a_listener(listening_socket):
    assert port_in_use("127.0.0.1", listening_socket.getsockname()[1]) is True


def test_port_in_use_is_false_for_a_free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        free_port = sock.getsockname()[1]
    assert port_in_use("127.0.0.1", free_port) is False


def test_preflight_refuses_a_busy_port(listening_socket):
    port = listening_socket.getsockname()[1]
    problem = preflight(Settings(_env_file=None, port=port))
    assert "already in use" in problem and "taskkill" in problem


def test_preflight_refuses_non_loopback_hosts():
    for host in ("0.0.0.0", "192.168.1.5", "example.com"):
        assert "not a loopback" in preflight(Settings(_env_file=None, host=host))


def test_preflight_passes_when_free_and_loopback():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        free_port = sock.getsockname()[1]
    assert preflight(Settings(_env_file=None, port=free_port)) is None


def test_startup_description_names_model_and_env_file():
    text = describe_settings(Settings(_env_file=None, ollama_model="x:1b"))
    assert "model=x:1b" in text and ".env" in text and "database=" in text
