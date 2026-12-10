from typing import Optional
from pydantic import BaseModel, ConfigDict, Field
from app.schemas.base_schema import APIResponse


# ============================================================================
# OUTBOUND SCHEMAS — AUTH & SSO SESSION
# ============================================================================

class SsoUserResponse(BaseModel):
    """Schema de saída para os dados seguros do usuário autenticado via SSO."""

    login: Optional[str] = Field(None, description="Login normalizado em minúsculas (sAMAccountName).")
    sam_account_name: Optional[str] = Field(None, description="sAMAccountName do usuário no domínio.")
    user_principal_name: Optional[str] = Field(None, description="User Principal Name (UPN) do domínio.")
    display_name: str = Field(..., description="Nome de exibição do usuário.")
    mail: Optional[str] = Field(None, description="E-mail corporativo do usuário.")
    department: Optional[str] = Field(None, description="Departamento informado pela sessão SSO.")
    title: Optional[str] = Field(None, description="Cargo/título do usuário.")
    office: Optional[str] = Field(None, description="Setor/lotação (Office) no Active Directory.")
    is_admin: bool = Field(False, description="Indica se o usuário possui permissão administrativa no sistema.")

    model_config = ConfigDict(from_attributes=True)


class AuthMePayload(BaseModel):
    """Payload interno de resposta da consulta de sessão (/auth/me)."""

    authenticated: bool = Field(..., description="Indica se há sessão SSO válida.")
    user: Optional[SsoUserResponse] = Field(None, description="Dados do usuário autenticado.")

    model_config = ConfigDict(from_attributes=True)


class SsoFallbackLoginPayload(BaseModel):
    """Payload quando o retorno com _sso=1 não possui sessão ativa e exige login manual."""

    authenticated: bool = Field(False, description="Sessão SSO não autenticada.")
    fallback_login_url: str = Field(
        ...,
        description="URL do gateway SSO (/entrar.php) para login por usuário e senha.",
    )

    model_config = ConfigDict(from_attributes=True)


class LogoutPayload(BaseModel):
    """Payload de confirmação do encerramento da sessão local/cache."""

    logged_out: bool = Field(True, description="Indica que a sessão local e o cache foram limpos.")

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# STANDARDIZED ENVELOPES — RESPONSE PAYLOADS
# ============================================================================

AuthMeResponse = APIResponse[AuthMePayload]
SsoFallbackLoginResponse = APIResponse[SsoFallbackLoginPayload]
LogoutResponse = APIResponse[LogoutPayload]