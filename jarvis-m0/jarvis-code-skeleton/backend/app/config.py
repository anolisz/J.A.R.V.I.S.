from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="JARVIS_", env_file=".env", extra="ignore")

    app_name: str = "J.A.R.V.I.S."
    env: str = "development"
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: str = "http://localhost:1420,http://127.0.0.1:1420,tauri://localhost"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3:8b"
    database_path: Path = Path("./data/jarvis.sqlite3")
    allowed_file_roots: str = ""
    approval_timeout_seconds: int = 30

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
