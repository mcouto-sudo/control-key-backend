import json
from typing import Any, List
from urllib.parse import quote_plus

from pydantic import computed_field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration manager using Pydantic Settings.

    Reads environment variables from system environment or a `.env` file.
    Default values defined here act as fallbacks.
    """

    # General API metadata
    PROJECT_NAME: str = "Control Keys API - Hospital Estadual de Franca"
    VERSION: str = "1.0.0"
    DESCRIPTION: str = "API RESTful para controle de chaves e movimentações."
    API_V1_STR: str = "/api/v1"

    # CORS configuration (Next.js frontend origins)
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "https://chaves.hefranca.com.br",
    ]

    # Aliases para compatibilidade com app/main.py
    @computed_field
    @property
    def APP_NAME(self) -> str:
        return self.PROJECT_NAME

    @computed_field
    @property
    def APP_VERSION(self) -> str:
        return self.VERSION

    # OpenAPI / Documentation routing paths
    DOCS_URL: str = "/docs"
    REDOC_URL: str = "/redoc"

    # Database connection parameters
    DB_USER: str = "control_keys_user"
    DB_PASSWORD: str = ""
    DB_HOST: str = "127.0.0.1"
    DB_PORT: int = 3306
    DB_NAME: str = "control_keys_db"

    @computed_field
    @property
    def DATABASE_URL(self) -> str:
        """Dynamically builds the MySQL connection string for SQLAlchemy.

        URL-encodes the password to safely handle special characters (@, :, #, etc.).
        """
        safe_password = quote_plus(self.DB_PASSWORD)
        return (
            f"mysql+pymysql://{self.DB_USER}:{safe_password}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        )

    # JWT Authentication and Security configuration
    SECRET_KEY: str = "sua_chave_secreta_super_segura_com_mais_de_32_caracteres_123456"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 30  # 43200

    # Gateway SSO Central (__Secure-HEF_SSO)
    SSO_GATEWAY_URL: str = "https://sso.hefranca.com.br"
    SSO_COOKIE_NAME: str = "__Secure-HEF_SSO"
    SSO_REVALIDATE_SECONDS: int = 120
    SSO_CA_BUNDLE: str | None = None  # Caminho do certificado CA interno, se necessário

    # Simulação apenas em desenvolvimento local (localhost / 127.0.0.1)
    SSO_DEV_SIMULATE: bool = False
    SSO_DEV_USER: dict[str, Any] | None = None

    # Regras de permissão no sistema
    # grupos: DN completo (comparação case-insensitive)
    # setores: trecho do Office do AD (sem acento, maiúsculas)
    # usuarios: sAMAccountName em minúsculas
    SSO_ACCESS_GROUPS: List[str] = []
    SSO_ACCESS_DEPARTMENTS: List[str] = []
    SSO_ACCESS_USERS: List[str] = []

    SSO_ADMIN_GROUPS: List[str] = []
    SSO_ADMIN_DEPARTMENTS: List[str] = []
    SSO_ADMIN_USERS: List[str] = []

    @field_validator("SSO_DEV_USER", mode="before")
    @classmethod
    def _parse_sso_dev_user(cls, value: Any) -> dict[str, Any] | None:
        if value is None or value == "":
            return None
        if isinstance(value, dict):
            return value
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return None
            if (raw.startswith("'") and raw.endswith("'")) or (
                raw.startswith('"') and raw.endswith('"')
            ):
                try:
                    decoded = json.loads(raw)
                    if isinstance(decoded, dict):
                        return decoded
                    if isinstance(decoded, str):
                        parsed_inner = json.loads(decoded)
                        return parsed_inner if isinstance(parsed_inner, dict) else None
                except json.JSONDecodeError:
                    pass
            try:
                parsed = json.loads(raw)
                return parsed if isinstance(parsed, dict) else None
            except json.JSONDecodeError:
                return None
        return None

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


# Instantiate settings singleton for application-wide usage
settings = Settings()