from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    app_name: str = "Pet Content Platform"
    database_url: str = f"sqlite:///{(DATA_DIR / 'app.db').as_posix()}"
    knowledge_dir: Path = DATA_DIR / "knowledge"
    checkpoint_db_path: Path = DATA_DIR / "checkpoints.db"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
