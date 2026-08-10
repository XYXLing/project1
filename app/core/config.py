from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    app_name: str = "Pet Content Platform"
    database_url: str = f"sqlite:///{(DATA_DIR / 'app.db').as_posix()}"
    knowledge_dir: Path = DATA_DIR / "knowledge"
    generated_dir: Path = DATA_DIR / "generated"
    export_dir: Path = DATA_DIR / "exports"
    template_dir: Path = PROJECT_ROOT / "app" / "templates"
    static_dir: Path = PROJECT_ROOT / "app" / "static"
    checkpoint_db_path: Path = DATA_DIR / "checkpoints.db"
    llm_provider: str = "fake"
    doubao_api_key: str | None = None
    doubao_model: str = "doubao-seed-2-0-pro-260215"
    doubao_base_url: str = "https://ark.cn-beijing.volces.com/api/v3"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
