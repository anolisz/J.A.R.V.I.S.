from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="JARVIS_", env_file=".env", extra="ignore")
    app_name: str = "J.A.R.V.I.S."
    env: str = "development"
    host: str = "127.0.0.1"
    port: int = 8000
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3:8b"
    database_path: Path = Path("./data/jarvis.sqlite3")
    allowed_file_roots: str = ""
    approval_timeout_seconds: int = 30

    def file_roots(self) -> list[Path]:
        return [Path(p).expanduser().resolve() for p in self.allowed_file_roots.split(";") if p.strip()]

@lru_cache
def get_settings() -> Settings:
    return Settings()
