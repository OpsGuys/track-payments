from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    database_url: str = "postgresql+asyncpg://trackpay:trackpay@localhost:5432/trackpay"

    # Leasing PDF directory
    leasing_pdf_dir: str = "/data/leasing-invoices"

    # App
    backend_url: str = "http://localhost:8000"
    frontend_origin: str = "http://localhost:5173"

    # Ollama (local LLM for invoice parsing; optional)
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    ollama_enabled: bool = True


settings = Settings()
