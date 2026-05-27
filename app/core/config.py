from urllib.parse import quote_plus

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_NAME: str = "Quizerai Backend"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True

    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_USER: str = "postgres"
    DB_PASSWORD: str = ""
    DB_NAME: str = "quizerai"

    REDIS_URL: str = "redis://localhost:6379/0"

    SECRET_KEY: str = "change-this-secret-key"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # ── Email ─────────────────────────────────────────────────────────────────
    # USE_SES=true  → send via Amazon SES SMTP endpoint  (production)
    # USE_SES=false → send via generic SMTP              (local dev / fallback)
    USE_SES: bool = False
    NOTIFICATION_FROM_EMAIL: str = "no-reply@quizerai.com"
    NOTIFICATION_FROM_NAME: str = "QuizerAI"

    # Amazon SES SMTP credentials
    # Obtain from AWS Console → SES → SMTP Settings → "Create SMTP credentials"
    # The SMTP password is NOT your IAM secret key — it's generated separately.
    SES_SMTP_HOST: str = "email-smtp.ap-south-1.amazonaws.com"
    SES_SMTP_PORT: int = 587
    SES_SMTP_USERNAME: str = ""   # IAM Access Key ID used as SMTP username
    SES_SMTP_PASSWORD: str = ""   # SES-generated SMTP password

    # Generic SMTP fallback (used when USE_SES=false)
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_TLS: bool = True
    SMTP_SSL: bool = False

    # ── AWS (S3 file uploads + other SDK usage) ───────────────────────────────
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    AWS_REGION: str = "ap-south-1"
    AWS_S3_BUCKET: str = "quizerai-uploads"

    # ── Firebase FCM push notifications (optional) ────────────────────────────
    # New approach: Firebase Admin SDK with a service account JSON file.
    # Either set the file path (dev/Docker) OR paste the full JSON as a string (ECS / CI).
    # Priority: FIREBASE_SERVICE_ACCOUNT_JSON > FIREBASE_SERVICE_ACCOUNT_PATH
    FIREBASE_SERVICE_ACCOUNT_PATH: str = ""  # e.g. "./firebase-service-account.json"
    FIREBASE_SERVICE_ACCOUNT_JSON: str = ""  # full JSON string (for ECS env vars)
    # Legacy server key — kept for backward compat only; Admin SDK is used when
    # either of the above two settings is present.
    FCM_SERVER_KEY: str = ""

    # ── App URLs ──────────────────────────────────────────────────────────────
    FRONTEND_URL: str = "http://localhost:3000"

    @property
    def DATABASE_URL(self) -> str:
        return (
            f"postgresql+psycopg2://{self.DB_USER}:{quote_plus(self.DB_PASSWORD)}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        )

    class Config:
        env_file = ".env"
        extra   = "ignore"   # silently drop env vars not declared as fields


settings = Settings()
