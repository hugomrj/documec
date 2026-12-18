from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Archivo Central"
    database_url: str = f"sqlite:///{BASE_DIR / 'storage' / 'archivo.db'}"
    storage_dir: Path = BASE_DIR / "storage"
    max_upload_mb: int = 50

    ocr_enabled: bool = True
    ocr_lang: str = "spa+eng"

    # Proveedor compatible con OpenAI (/chat/completions). Opcional.
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""

    @property
    def sqlalchemy_database_url(self) -> str:
        """URL lista para SQLAlchemy.

        El proyecto usa psycopg 3 (`postgresql+psycopg://`). Si en el `.env` se
        escribe `postgresql://...` o `postgres://...` (lo habitual), se añade el
        driver automáticamente para no depender de psycopg2.
        """
        url = (self.database_url or "").strip()
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://") :]
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://") :]
        return url


settings = Settings()
