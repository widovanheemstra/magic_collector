"""Typed application settings, read from the environment and ``.env``.

Every setting is documented in ``docs/user/configuration.md`` and listed in
``.env.example``; a test keeps all three in step.
"""

import ipaddress
import os

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SQLITE_PREFIX = "sqlite:///"


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    # Accepts a SQLAlchemy-style URL or, for older .env files, a bare path in DATABASE.
    database_url: str = Field(
        default=SQLITE_PREFIX + "magic_collector.db",
        validation_alias=AliasChoices("database_url", "database"),
    )
    secret_key: str | None = None
    debug: bool = False
    host: str = "127.0.0.1"
    port: int = Field(default=5001, ge=1, le=65535)
    log_level: str = "INFO"
    # Per-install files that are not code: the generated secret key, uploads.
    instance_dir: str = "instance"
    # Where tile image uploads are stored; empty means <instance_dir>/uploads.
    upload_dir: str = ""
    # Largest accepted request body (uploads included), in megabytes.
    max_upload_mb: int = Field(default=5, ge=1, le=100)
    # Rate limits (Flask-Limiter syntax, per client address).
    rate_limit_enabled: bool = True
    rate_limit_scryfall: str = "10 per minute"
    rate_limit_api: str = "120 per minute"
    rate_limit_storage: str = "memory://"

    @field_validator("database_url")
    @classmethod
    def _normalise_database_url(cls, value: str) -> str:
        if "://" not in value:
            return SQLITE_PREFIX + value
        if not value.startswith(SQLITE_PREFIX):
            raise ValueError("only sqlite:/// URLs are supported at the moment")
        return value

    @field_validator("log_level")
    @classmethod
    def _check_log_level(cls, value: str) -> str:
        level = value.upper()
        if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("must be one of DEBUG, INFO, WARNING, ERROR, CRITICAL")
        return level

    @model_validator(mode="after")
    def _refuse_debug_on_public_host(self):
        if self.debug and not _is_loopback(self.host):
            raise ValueError(
                f"debug mode is only allowed on a loopback host, not {self.host!r}: "
                "the debugger allows remote code execution. Set DEBUG=false or HOST=127.0.0.1."
            )
        return self

    @property
    def is_local(self) -> bool:
        """True when the server only listens on a loopback address (local use)."""
        return _is_loopback(self.host)

    @property
    def upload_path(self) -> str:
        """Folder for uploaded tile images."""
        return self.upload_dir or os.path.join(self.instance_dir, "uploads")

    @property
    def database_path(self) -> str:
        """Filesystem path of the SQLite database."""
        return self.database_url[len(SQLITE_PREFIX) :]
