from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="EML_", extra="ignore")

    storage_dir: Path = PROJECT_ROOT / "storage"
    tmp_dir: Path = PROJECT_ROOT / "tmp"
    db_path: Path = PROJECT_ROOT / "eml_parser.db"

    # Extract limits
    max_archive_bytes: int = 5 * 1024 * 1024 * 1024  # 5 GB
    max_files: int = 50_000
    max_single_file_bytes: int = 500 * 1024 * 1024  # 500 MB
    max_depth: int = 5

    # Trash retention
    trash_retention_days: int = 30

    # CORS
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]


settings = Settings()
settings.storage_dir.mkdir(parents=True, exist_ok=True)
settings.tmp_dir.mkdir(parents=True, exist_ok=True)
