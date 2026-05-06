from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    # App
    APP_ENV: str = "development"
    SECRET_KEY: str = "change-me-in-production"

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://itsm:itsm@localhost:5432/itsm_ai"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # Anthropic
    ANTHROPIC_API_KEY: str
    AI_MODEL: str = "claude-opus-4-6"
    AI_MAX_TOKENS: int = 4096

    # CORS
    ALLOWED_ORIGINS: List[str] = ["http://localhost:3000"]

    # Ticket Processing
    AUTO_RESOLVE_CONFIDENCE_THRESHOLD: float = 0.85
    ESCALATION_CONFIDENCE_THRESHOLD: float = 0.50
    MAX_AUTO_RESOLUTION_ATTEMPTS: int = 3

    # Celery
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
