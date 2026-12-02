from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    database_url: str = (
        "postgresql+asyncpg://vacancy:secret@localhost:5432/vacancies"
    )
    search_query: str = "python разработчик"
    area: int = 113
    per_page: int = 100
    refresh_interval_minutes: int = 15
    liveness_batch_size: int = 200
    max_pages: int = 5
    page_delay_seconds: float = 5
    hh_user_agent: str = "VacancyParser/1.0 (your-real-email@yourdomain.com)"


settings = Settings()
