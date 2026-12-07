from typing import Optional
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+psycopg2://skilltwin:skilltwin@localhost:5432/skilltwin"
    TEST_DATABASE_URL: str = "postgresql+psycopg2://skilltwin:skilltwin@localhost:5432/skilltwin_test"
    FRONTEND_URL: str = "http://localhost:3000"
    ALLOWED_ORIGINS: Optional[str] = None  # Comma-separated CORS origins for production
    ENVIRONMENT: str = "development"

    # Environment-based LLM provider configuration (never hardcoded)
    LLM_PROVIDER: str = "none"  # "none" | "openai" | "gemini" | "anthropic" | "ollama"
    LLM_API_KEY: Optional[str] = None
    LLM_MODEL: str = "gpt-4o-mini"
    LLM_BASE_URL: Optional[str] = None
    LLM_TIMEOUT_SECONDS: float = 45.0
    AUTO_GENERATE_ON_SKILL_EVENT: bool = True
    AUTO_GENERATE_MIN_QUESTIONS: int = 5

    class Config:
        env_file = ".env"

settings = Settings()
