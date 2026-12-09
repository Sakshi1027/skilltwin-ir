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

    # Phase 19B: Production JWT, Cookie & Rate-Limit Configuration
    JWT_SECRET: str = "dev-only-insecure-secret-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    REFRESH_COOKIE_NAME: str = "skilltwin_refresh"
    CSRF_COOKIE_NAME: str = "skilltwin_csrf"
    COOKIE_SAMESITE: Optional[str] = None
    COOKIE_SECURE: Optional[bool] = None
    AUTH_RATE_LIMIT_MAX_ATTEMPTS: int = 10
    AUTH_RATE_LIMIT_WINDOW_SECONDS: int = 60
    TRUSTED_PROXY_COUNT: int = 0

    # Phase 19B: Azure Blob Storage for Resumes (local filesystem fallback when unset in dev/CI)
    AZURE_STORAGE_CONNECTION_STRING: Optional[str] = None
    AZURE_STORAGE_CONTAINER_NAME: str = "resumes"
    ALLOW_LOCAL_STORAGE_IN_PRODUCTION: bool = False

    class Config:
        env_file = ".env"

settings = Settings()
