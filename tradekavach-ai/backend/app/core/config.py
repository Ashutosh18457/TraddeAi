from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List


DEFAULT_DEV_JWT = "dev_only_change_before_production_32chars"


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    app_name: str = "TradeKavach AI"
    app_env: str = "development"
    api_prefix: str = "/api/v1"

    database_url: str = "sqlite:///./tradekavach_dev.db"
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret_key: str = DEFAULT_DEV_JWT
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    encryption_key: str = ""
    encryption_key_previous: str = ""

    lockout_max_failed_attempts: int = 5
    lockout_duration_minutes: int = 15
    secure_cookies: bool = False

    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    max_upload_bytes: int = 10 * 1024 * 1024
    upload_dir: str = "./uploads"
    rate_limit_requests_per_minute: int = 120

    openai_api_key: str = ""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    def validate_production_secrets(self) -> None:
        """Fail fast in production if default or weak secrets are configured."""
        if self.app_env.lower() == "production":
            if self.jwt_secret_key == DEFAULT_DEV_JWT or len(self.jwt_secret_key) < 32:
                raise RuntimeError("Production JWT_SECRET_KEY must be a unique secret of at least 32 characters.")
            if not self.encryption_key:
                raise RuntimeError("Production ENCRYPTION_KEY must be explicitly configured.")
            if "*" in self.cors_origin_list:
                raise RuntimeError("Wildcard CORS origins are forbidden in production.")


settings = Settings()
