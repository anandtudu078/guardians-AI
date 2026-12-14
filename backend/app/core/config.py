from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "Guardians"
    VERSION: str = "1.0.0-MVP"
    API_V1_STR: str = "/v1"

    # Database URL for Supabase PostgreSQL (will be loaded from .env)
    DATABASE_URL: str

    # Security / API Key for agents connecting to our gateway
    GATEWAY_API_KEY: str

    # Reject agent intercept calls that do not present a valid gkey token
    REQUIRE_API_KEY: bool = False

    # Comma-separated browser origins allowed to call the gateway
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Log every SQL statement; useful locally, noisy (and leaks payloads) in production
    SQL_ECHO: bool = False

    # Deployment environment; production enables JSON logs and enforces hardening
    ENVIRONMENT: str = "development"

    # When true, refuse to continue if the audit row cannot be persisted.
    # Default is fail-open so a database blip never freezes every agent.
    AUDIT_FAIL_CLOSED: bool = False

    # Per-caller interception limit per minute; 0 disables rate limiting
    RATE_LIMIT_PER_MINUTE: int = 120

    # Maximum HTTP request body in bytes; 0 disables the guard. Rate limiting
    # caps request count, so without this a single oversized payload can still
    # exhaust memory or the audit table.
    MAX_REQUEST_BODY_BYTES: int = 262_144

    # Where the rate-limit counters live. "memory" is per-process and therefore
    # multiplies the effective limit by the replica count; "database" shares the
    # Postgres/SQLite counter table; "edge" means a gateway/CDN enforces it.
    RATE_LIMIT_BACKEND: str = "memory"

    # How long the alert webhook delivery may block its worker thread
    ALERT_WEBHOOK_TIMEOUT_SECONDS: float = 5.0

    # Optional shared secret; when set, deliveries carry an HMAC-SHA256
    # signature over "<timestamp>.<body>" so the receiver can verify them.
    ALERT_WEBHOOK_SECRET: str = ""

    # Retry transient webhook failures (network, 429, 5xx) with backoff
    ALERT_WEBHOOK_MAX_ATTEMPTS: int = 3
    ALERT_WEBHOOK_RETRY_DELAY_SECONDS: float = 0.5

    # Delete audit rows older than the console's retention_days on a timer
    RETENTION_SWEEP_ENABLED: bool = True
    RETENTION_SWEEP_INTERVAL_MINUTES: int = 60

    # Opt-in: POST the sanitized payload to an allowlisted integration forward_url.
    # Default off because it turns the gateway into an executing proxy.
    FORWARD_MODE_ENABLED: bool = False
    FORWARD_ALLOWED_HOSTS: str = ""
    FORWARD_TIMEOUT_SECONDS: float = 10.0

    # Pydantic configuration to read from a local .env file
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    @model_validator(mode="after")
    def _enforce_production_hardening(self) -> "Settings":
        """Fail closed instead of silently running an open gateway in production."""
        backend = self.RATE_LIMIT_BACKEND.strip().lower()
        if backend not in {"memory", "database", "edge"}:
            raise ValueError(
                "RATE_LIMIT_BACKEND must be one of memory, database, or edge."
            )
        self.RATE_LIMIT_BACKEND = backend

        if self.ENVIRONMENT.lower() in {"production", "prod"}:
            if backend == "memory":
                raise ValueError(
                    "RATE_LIMIT_BACKEND must be 'database' or 'edge' in production; "
                    "an in-process limiter lets every replica serve the full limit."
                )
            if not self.REQUIRE_API_KEY:
                raise ValueError(
                    "REQUIRE_API_KEY must be true in production; refusing to start "
                    "a gateway that accepts unauthenticated agent calls."
                )
            if len(self.GATEWAY_API_KEY) < 16 or self.GATEWAY_API_KEY.startswith("replace-"):
                raise ValueError(
                    "GATEWAY_API_KEY must be a real, long random value in production."
                )
            if self.FORWARD_MODE_ENABLED and not self.forward_allowed_hosts:
                raise ValueError(
                    "FORWARD_ALLOWED_HOSTS must list at least one host when "
                    "FORWARD_MODE_ENABLED is true; an open forwarder is an SSRF vector."
                )
        return self

    @property
    def forward_allowed_hosts(self) -> frozenset[str]:
        """Allowlisted hosts for forward mode, lowercased for comparison."""
        return frozenset(
            host.strip().lower()
            for host in self.FORWARD_ALLOWED_HOSTS.split(",")
            if host.strip()
        )


# Instantiate settings to be imported across the app
settings = Settings()