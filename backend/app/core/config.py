"""Environment-based application configuration."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_WEBHOOK_SECRET = "dev-webhook-secret-change-me"  # noqa: S105
DEFAULT_ADMIN_TOKEN = "dev-admin-token-change-me"  # noqa: S105

DEFAULT_MONITORED_SERVICES = (
    "web-api|selfheal-web-api|http://web-api:8080/health,"
    "payment-worker|selfheal-payment-worker|http://payment-worker:8080/health,"
    "log-writer|selfheal-log-writer|http://log-writer:8080/health"
)
DEFAULT_ALLOWED_CONTAINERS = "selfheal-web-api,selfheal-payment-worker,selfheal-log-writer"


@dataclass(frozen=True)
class ServiceTarget:
    """Definition of a single monitored service."""

    name: str
    container_name: str
    health_url: str


def normalize_database_url(url: str) -> str:
    """Normalize postgres:// or postgresql:// URLs to use psycopg v3 driver."""
    cleaned = url.strip()
    if not cleaned:
        return "sqlite:///./selfheal.db"
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
    return cleaned


class Settings(BaseSettings):
    """Application settings loaded strictly from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # Core mode
    APP_MODE: Literal["local", "demo"] = "local"
    REMEDIATION_PROVIDER: Literal["docker", "simulation"] | None = None

    # Database
    DATABASE_URL: str = "sqlite:///./selfheal.db"

    # Security & CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000"
    WEBHOOK_SECRET: str = DEFAULT_WEBHOOK_SECRET
    ADMIN_TOKEN: str = DEFAULT_ADMIN_TOKEN

    # Monitored services & Docker
    MONITORED_SERVICES: str = DEFAULT_MONITORED_SERVICES
    ALLOWED_CONTAINERS: str = DEFAULT_ALLOWED_CONTAINERS
    DOCKER_HOST: str = "tcp://docker-proxy:2375"
    PROMETHEUS_URL: str = "http://prometheus:9090"
    DEMO_LOG_DIR: str = "/demo-logs"
    CHAOS_DIR: str = "/chaos"

    # Remediation policy
    RECOVERY_COOLDOWN_SECONDS: int = Field(default=30, ge=0)
    MAX_ACTIONS_PER_WINDOW: int = Field(default=5, ge=1)
    ACTION_WINDOW_SECONDS: int = Field(default=900, ge=1)
    MAX_RECOVERY_ATTEMPTS: int = Field(default=2, ge=1)
    HEALTHCHECK_RETRIES: int = Field(default=5, ge=1)
    HEALTHCHECK_INTERVAL_SECONDS: float = Field(default=3.0, ge=0.0)
    RECENT_RECOVERY_GRACE_SECONDS: int = Field(default=90, ge=0)

    # Simulation & rate limiting
    SIM_TICK_SECONDS: float = Field(default=5.0, gt=0.0)
    DEMO_RATE_LIMIT_PER_MINUTE: int = Field(default=10, ge=1)

    # Logging
    LOG_LEVEL: str = "INFO"

    # LLM configuration
    LLM_PROVIDER: Literal["auto", "ollama", "hosted", "template"] = "auto"
    OLLAMA_URL: str = ""
    OLLAMA_MODEL: str = "llama3.2:1b"
    LLM_API_BASE_URL: str = ""
    LLM_API_KEY: str = ""
    LLM_MODEL: str = ""
    LLM_TIMEOUT_SECONDS: float = Field(default=20.0, gt=0.0)

    # JIRA configuration
    JIRA_BASE_URL: str = ""
    JIRA_EMAIL: str = ""
    JIRA_API_TOKEN: str = ""
    JIRA_PROJECT_KEY: str = ""
    JIRA_ISSUE_TYPE: str = "Task"

    @field_validator("DATABASE_URL")
    @classmethod
    def _normalize_db_url(cls, value: str) -> str:
        return normalize_database_url(value)

    @field_validator("CORS_ORIGINS")
    @classmethod
    def _validate_cors(cls, value: str) -> str:
        origins = [item.strip() for item in value.split(",") if item.strip()]
        if not origins:
            raise ValueError("CORS_ORIGINS must specify at least one explicit origin.")
        if any(origin == "*" for origin in origins):
            raise ValueError("CORS_ORIGINS must not contain wildcard '*'.")
        return ",".join(origins)

    @field_validator("REMEDIATION_PROVIDER", mode="before")
    @classmethod
    def _empty_provider_to_none(cls, value: str | None) -> str | None:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def _validate_mode_defaults(self) -> Settings:
        if self.REMEDIATION_PROVIDER is None:
            self.REMEDIATION_PROVIDER = "simulation" if self.APP_MODE == "demo" else "docker"
        if self.APP_MODE == "demo" and self.ADMIN_TOKEN == DEFAULT_ADMIN_TOKEN:
            raise ValueError("ADMIN_TOKEN must be set to a non-default secret when APP_MODE=demo.")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.CORS_ORIGINS.split(",") if item.strip()]

    @property
    def allowed_container_set(self) -> frozenset[str]:
        return frozenset(
            item.strip() for item in self.ALLOWED_CONTAINERS.split(",") if item.strip()
        )

    @property
    def service_targets(self) -> list[ServiceTarget]:
        targets: list[ServiceTarget] = []
        for entry in self.MONITORED_SERVICES.split(","):
            raw = entry.strip()
            if not raw:
                continue
            parts = [p.strip() for p in raw.split("|")]
            if len(parts) != 3 or not all(parts):
                raise ValueError(
                    f"Invalid MONITORED_SERVICES entry '{raw}'. "
                    "Expected 'name|container_name|health_url'."
                )
            targets.append(
                ServiceTarget(name=parts[0], container_name=parts[1], health_url=parts[2])
            )
        return targets

    @property
    def service_map(self) -> dict[str, ServiceTarget]:
        return {target.name: target for target in self.service_targets}

    @property
    def jira_configured(self) -> bool:
        return all(
            [
                self.JIRA_BASE_URL.strip(),
                self.JIRA_EMAIL.strip(),
                self.JIRA_API_TOKEN.strip(),
                self.JIRA_PROJECT_KEY.strip(),
            ]
        )

    @property
    def secret_values(self) -> list[str]:
        """Exact non-empty secrets to strip from logs, LLM prompts, and tickets."""
        candidates = [
            self.WEBHOOK_SECRET,
            self.ADMIN_TOKEN,
            self.LLM_API_KEY,
            self.JIRA_API_TOKEN,
        ]
        return [
            val
            for val in candidates
            if val and val not in (DEFAULT_WEBHOOK_SECRET, DEFAULT_ADMIN_TOKEN) and len(val) >= 6
        ]

    @property
    def using_default_webhook_secret(self) -> bool:
        return self.WEBHOOK_SECRET == DEFAULT_WEBHOOK_SECRET

    @property
    def using_default_admin_token(self) -> bool:
        return self.ADMIN_TOKEN == DEFAULT_ADMIN_TOKEN


@lru_cache
def get_settings() -> Settings:
    """Return cached settings loaded from environment."""
    return Settings()
