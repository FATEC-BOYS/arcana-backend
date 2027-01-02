from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)
    environment: Literal["development", "test", "production"] = Field(
        default="development", validation_alias="ARCANA_ENV"
    )
    retrieval_limit: int = Field(default=36, ge=5, le=60)
    daily_chart_limit: int = Field(default=30, ge=1, le=1000)
    daily_message_limit: int = Field(default=60, ge=1, le=1000)
    max_job_attempts: int = Field(default=3, ge=1, le=5)
    max_context_chars: int = Field(default=96000, ge=8000, le=200000)
    app_name: str = "Arcana API"
    database_url: str = "postgresql+psycopg://arcana:arcana@localhost:5432/arcana"
    cors_origins: list[str] = ["http://localhost:4200"]
    openai_api_key: SecretStr | None = None
    llm_model: str = "gpt-4.1-mini"
    embedding_model: str = "text-embedding-3-small"
    moderation_model: str = "omni-moderation-latest"
    # Local hour at which the night of the nameless card ends and another card may be turned.
    night_ends_hour: int = Field(default=6, ge=0, le=23)
    daily_reading_limit: int = Field(default=5, ge=1, le=1000)
    max_messages_per_reading: int = Field(default=30, ge=1, le=100)
    auth_window_seconds: int = Field(default=900, ge=60, le=86400)
    auth_attempt_limit: int = Field(default=20, ge=1, le=10000)
    auth_account_attempt_limit: int = Field(default=10, ge=1, le=10000)
    auth_session_attempt_limit: int = Field(default=120, ge=1, le=10000)
    # Opt in only after validating the actual edge proxy's source ranges.
    trusted_proxy_cidrs: list[str] = []
    ai_release_approved: bool = False
    daily_provider_call_limit: int = Field(default=300, ge=1, le=100000)
    # Random in production. Pseudonymizes rate-limit keys and makes the links of the orders.
    rate_limit_secret: SecretStr = SecretStr("local-development-only")
    public_frontend_url: str = "http://localhost:4200"
    captcha_enabled: bool = False
    turnstile_secret_key: SecretStr | None = None
    turnstile_hostnames: list[str] = []
    mail_transport: Literal["smtp", "resend"] = "smtp"
    mail_from: str | None = None
    resend_api_key: SecretStr | None = None
    # Set on the API only after verifying the worker's credentials.
    resend_delivery_ready: bool = False
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from: str | None = None
    # Sale of the sky frame. It stays closed until every value below and the mail are set.
    pix_key: str | None = Field(default=None, max_length=77)
    pix_name: str | None = None
    pix_city: str | None = None
    order_price_cents: int | None = Field(default=None, ge=1, le=10_000_000)
    seller_email: str | None = None
    # Longest wait for the payment to be checked by hand.
    order_hours: int = Field(default=24, ge=1, le=168)
    order_link_days: int = Field(default=30, ge=1, le=365)
    order_abandoned_days: int = Field(default=30, ge=1, le=365)

    # The press draws the sky frames in a process of its own.
    press_node: str = "node"
    press_dir: str = "press"
    press_slots: int = Field(default=2, ge=1, le=16)
    press_timeout_seconds: int = Field(default=30, ge=5, le=120)
    # Nobody gets a clean or a large picture before paying, so the limit itself has a ceiling.
    preview_max_side: int = Field(default=1200, ge=400, le=1200)
    preview_attempt_limit: int = Field(default=300, ge=1, le=10000)
    # Who runs the house, by the e-mail of an account that confirmed it. Nobody until it is set.
    admin_email: str | None = None
    # How long the administration stays open after each code.
    admin_minutes: int = Field(default=30, ge=5, le=480)
    # The care with the question of who has no account: questions of one address in each
    # AUTH_WINDOW_SECONDS, and calls of everyone in a day.
    care_attempt_limit: int = Field(default=120, ge=1, le=10000)
    daily_care_call_limit: int = Field(default=200, ge=1, le=100000)
    # Cards of the night for who has no account, from one address in each AUTH_WINDOW_SECONDS.
    visitor_card_attempt_limit: int = Field(default=120, ge=1, le=10000)
    visit_attempt_limit: int = Field(default=300, ge=1, le=100000)
    # Where a day starts in the numbers of the house.
    report_timezone: str = "America/Sao_Paulo"

    @property
    def mail_sender(self) -> str | None:
        return self.mail_from or self.smtp_from

    @property
    def mail_configured(self) -> bool:
        if self.mail_transport == "resend":
            return bool(self.mail_sender and self.resend_delivery_ready)
        return bool(self.mail_sender and self.smtp_host)

    @property
    def password_recovery_configured(self) -> bool:
        return self.mail_configured

    @property
    def sales_open(self) -> bool:
        return bool(
            self.pix_key and self.pix_name and self.pix_city and self.order_price_cents
            and self.seller_email and self.mail_configured
        )

    @property
    def ai_configured(self) -> bool:
        return bool(self.openai_api_key and (
            self.environment != "production" or self.ai_release_approved
        ))

    @model_validator(mode="after")
    def production_settings(self):
        if self.environment == "production" and len(self.rate_limit_secret.get_secret_value()) < 32:
            raise ValueError("Production requires RATE_LIMIT_SECRET with at least 32 characters")
        if self.captcha_enabled and (
            not self.turnstile_secret_key
            or not self.turnstile_secret_key.get_secret_value().strip()
            or not self.turnstile_hostnames
            or any(not hostname.strip() or "*" in hostname for hostname in self.turnstile_hostnames)
        ):
            raise ValueError("CAPTCHA requires a secret and explicit allowed hostnames")
        from ipaddress import ip_network
        from zoneinfo import ZoneInfo

        ZoneInfo(self.report_timezone)
        for cidr in self.trusted_proxy_cidrs:
            if ip_network(cidr, strict=True).prefixlen == 0:
                raise ValueError("TRUSTED_PROXY_CIDRS must not trust all addresses")
        if "*" in self.cors_origins:
            raise ValueError("Use explicit frontend origins, not wildcard CORS")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
