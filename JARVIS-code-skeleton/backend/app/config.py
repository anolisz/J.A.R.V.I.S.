from functools import lru_cache
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import urlparse

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def is_loopback_host(host: str | None) -> bool:
    if not host:
        return False
    if host == "localhost":
        return True
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


# Anchored to this file so the same .env and data folder are used no matter where the server
# is started from (a relative path would silently pick up a different folder's files).
BACKEND_DIR = Path(__file__).resolve().parents[1]
ENV_FILE = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="JARVIS_", env_file=ENV_FILE, extra="ignore", env_ignore_empty=True
    )

    app_name: str = "J.A.R.V.I.S."
    env: str = "development"
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: str = (
        "http://localhost:1420,http://127.0.0.1:1420,tauri://localhost,http://tauri.localhost"
    )
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_allow_remote: bool = False
    ollama_model: str = "qwen3:4b-instruct-2507-q4_K_M"
    ollama_think: str = "false"
    ollama_num_ctx: int = Field(default=4096, ge=512)
    ollama_keep_alive: str = "10m"
    # Sampling overrides. Unset (empty) means "use the model's own defaults".
    ollama_temperature: float | None = Field(default=None, ge=0, le=2)
    ollama_top_p: float | None = Field(default=None, gt=0, le=1)
    ollama_top_k: int | None = Field(default=None, ge=1)
    ollama_repeat_penalty: float | None = Field(default=None, ge=0.5, le=2)
    ollama_timeout_seconds: int = Field(default=120, ge=5)
    context_max_messages: int = Field(default=20, ge=2)
    context_max_chars: int = Field(default=6000, ge=500)
    database_path: Path = Path("./data/jarvis.sqlite3")
    allowed_file_roots: str = ""
    approval_timeout_seconds: int = 30

    @field_validator("ollama_think")
    @classmethod
    def _think_not_empty(cls, value: str) -> str:
        value = value.strip().lower()
        if not value:
            raise ValueError("JARVIS_OLLAMA_THINK must be true, false, default or a model level")
        return value

    @model_validator(mode="after")
    def _anchor_database_path(self) -> "Settings":
        if not self.database_path.is_absolute():
            self.database_path = BACKEND_DIR / self.database_path
        return self

    @model_validator(mode="after")
    def _ollama_must_be_local(self) -> "Settings":
        host = urlparse(self.ollama_base_url).hostname
        if not self.ollama_allow_remote and not is_loopback_host(host):
            raise ValueError(
                "JARVIS_OLLAMA_BASE_URL points to a non-local host; prompts would leave this "
                "computer. Set JARVIS_OLLAMA_ALLOW_REMOTE=true to allow it explicitly."
            )
        return self

    def think_value(self) -> bool | str | None:
        """Value for Ollama's top-level `think` field; None means omit it (model default)."""
        if self.ollama_think == "default":
            return None
        if self.ollama_think in ("true", "false"):
            return self.ollama_think == "true"
        return self.ollama_think  # model-defined level, e.g. "low" for gpt-oss

    def file_roots(self) -> list[Path]:
        """Allowed folders for file tools. Entries must be absolute; anything else is an error.

        A relative entry would silently resolve against the current working directory, which
        changes with where the server was started, so it is refused instead of guessed.
        """
        roots: list[Path] = []
        for raw in self.allowed_file_roots.split(";"):
            entry = raw.strip()
            if not entry:
                continue
            path = Path(entry).expanduser()
            if not path.is_absolute():
                raise ValueError(f"JARVIS_ALLOWED_FILE_ROOTS entry is not absolute: {entry!r}")
            roots.append(path.resolve())
        return roots

    def cors_origin_list(self) -> list[str]:
        """Exact origins only. A wildcard is rejected because it would defeat the allowlist."""
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        if "*" in origins:
            raise ValueError("JARVIS_CORS_ORIGINS must not contain '*'")
        return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()
