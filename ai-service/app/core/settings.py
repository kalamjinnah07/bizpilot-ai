from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    service_name: str = "BizPilot AI Service"
    service_host: str = "127.0.0.1"
    service_port: int = Field(default=8001, ge=1, le=65535)
    log_level: Literal["critical", "error", "warning", "info", "debug"] = "info"
    db_host: str = "127.0.0.1"
    db_port: int = Field(default=3306, ge=1, le=65535)
    db_name: str = "bizpilot_ai"
    db_readonly_user: str = ""
    db_readonly_password: SecretStr = SecretStr("")
    db_connect_timeout: int = Field(default=5, ge=1, le=60)

    model_config = SettingsConfigDict(case_sensitive=False, extra="ignore")


settings = Settings()
