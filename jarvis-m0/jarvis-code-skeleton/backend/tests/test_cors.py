import httpx
import pytest

from app.config import Settings
from app.main import create_app

PREFLIGHT = {
    "Access-Control-Request-Method": "POST",
    "Access-Control-Request-Headers": "content-type",
}


def _client(**overrides) -> httpx.AsyncClient:
    # ASGITransport does not run the lifespan, so no database or Ollama client is created.
    app = create_app(Settings(_env_file=None, **overrides))
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def _preflight(origin: str, **overrides) -> httpx.Response:
    async with _client(**overrides) as client:
        return await client.options("/api/chat", headers={"Origin": origin, **PREFLIGHT})


@pytest.mark.parametrize(
    "origin", ["http://localhost:1420", "http://127.0.0.1:1420", "tauri://localhost"]
)
async def test_default_dev_origins_pass_preflight(origin):
    response = await _preflight(origin)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin


@pytest.mark.parametrize("origin", ["http://evil.example", "http://127.0.0.1:9999", "null"])
async def test_unlisted_origins_are_rejected(origin):
    response = await _preflight(origin)
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


async def test_origins_come_from_settings():
    custom = {"cors_origins": "http://example.test:1234"}
    assert (await _preflight("http://example.test:1234", **custom)).status_code == 200
    assert (await _preflight("http://127.0.0.1:1420", **custom)).status_code == 400


def test_wildcard_origin_is_refused():
    with pytest.raises(ValueError, match="must not contain"):
        create_app(Settings(_env_file=None, cors_origins="http://a.test,*"))
