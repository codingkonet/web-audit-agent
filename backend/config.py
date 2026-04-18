from pydantic_settings import BaseSettings
from typing import List
import json


class Settings(BaseSettings):
    ANTHROPIC_API_KEY: str = ""
    DATABASE_URL: str = "sqlite:///./web_audit.db"
    REDIS_URL: str = "redis://localhost:6379/0"
    SECRET_KEY: str = "changeme"
    BACKEND_CORS_ORIGINS: str = '["http://localhost:3000"]'

    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    NOTIFICATION_FROM_EMAIL: str = "noreply@webaudit.app"
    SLACK_DEFAULT_WEBHOOK: str = ""

    DEFAULT_MAX_PAGES: int = 50
    DEFAULT_MAX_DEPTH: int = 3
    SCAN_TIMEOUT_SECONDS: int = 300
    REQUEST_TIMEOUT_SECONDS: int = 15
    MAX_CONCURRENT_REQUESTS: int = 10
    RESPECT_ROBOTS_TXT: bool = True
    USE_PLAYWRIGHT_DEFAULT: bool = False

    @property
    def cors_origins(self) -> List[str]:
        try:
            return json.loads(self.BACKEND_CORS_ORIGINS)
        except Exception:
            return ["http://localhost:3000"]

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
