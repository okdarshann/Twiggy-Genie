"""All configuration comes from environment variables or a local .env file."""
from decimal import Decimal
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseSettings):
    """Kept separate so migrations and imports do not need JWT secrets."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: SecretStr


class Settings(DatabaseSettings):
    jwt_secret: SecretStr = Field(min_length=32)
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    jwt_issuer: str = "twiggy-genie"
    jwt_audience: str = "twiggy-genie-api"
    access_token_expire_minutes: int = Field(default=60, gt=0)
    eval_token_expire_minutes: int = Field(default=1440, gt=0)
    app_env: str = "development"
    cors_origins: str = ""
    # MCP transport protection. Localhost is always allowed outside production.
    mcp_public_url: str = "http://localhost:8000/mcp"
    mcp_allowed_hosts: str = ""  # Extra Host values, comma separated.
    mcp_allowed_origins: str = ""  # Browser origins allowed to call /mcp.

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_database_settings() -> DatabaseSettings:
    return DatabaseSettings()


@lru_cache
def get_settings() -> Settings:
    return Settings()


class CommerceSettings(BaseSettings):
    """Delivery and simulator settings. Needs no secrets, so the simulator can load it."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    delivery_average_speed_kmh: float = Field(default=25, gt=0, allow_inf_nan=False)
    delivery_road_distance_multiplier: float = Field(default=1.25, ge=1, allow_inf_nan=False)
    order_accept_delay_seconds: int = Field(default=5, ge=0)
    order_prepare_delay_seconds: int = Field(default=10, ge=0)
    order_dispatch_delay_seconds: int = Field(default=15, ge=0)
    order_delivery_delay_seconds: int = Field(default=20, ge=0)
    order_simulator_poll_seconds: float = Field(default=2, gt=0)
    # Flat placeholder fee: the dataset has no delivery-fee data.
    delivery_fee_inr: Decimal = Field(default=Decimal("40.00"), ge=0, decimal_places=2)
    order_confirmation_ttl_seconds: int = Field(default=300, gt=0, le=3600)
    high_value_order_threshold_inr: Decimal = Field(default=Decimal("2000"), gt=0)
    approximate_evaluation_delivery_enabled: bool = True
    # Held only by the trusted orchestration layer. Unset = high-value orders are refused.
    trusted_approval_key: SecretStr | None = None

    @field_validator("trusted_approval_key", mode="before")
    @classmethod
    def check_key(cls, value: object) -> object:
        if value is None or value == "":
            return None
        if isinstance(value, str) and len(value) < 32:
            raise ValueError("TRUSTED_APPROVAL_KEY must be at least 32 characters")
        return value


@lru_cache
def get_commerce_settings() -> CommerceSettings:
    return CommerceSettings()
