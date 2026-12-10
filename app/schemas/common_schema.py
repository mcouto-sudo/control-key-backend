from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field
from app.schemas.base_schema import APIResponse


# ============================================================================
# OUTBOUND SCHEMAS — COMMON LOOKUPS (KEYS, BLOCKS, FLOORS, STATUSES, USERS, JOBS)
# ============================================================================

class CommonLocationOptionResponse(BaseModel):
    """Schema de saída para opções de Bloco e Andar (public_id, nome e has_floors)."""

    public_id: str = Field(..., description="Public UUID do registro (Bloco ou Andar).")
    nome: str = Field(..., description="Nome do Bloco ou Andar.")
    has_floors: Optional[bool] = Field(
        None,
        description="Indica se o bloco possui andares (aplicável a blocos).",
    )

    model_config = ConfigDict(from_attributes=True)


class CommonKeyOptionResponse(BaseModel):
    """Schema de saída para opções/consultas rápidas de Chaves no Common."""

    public_id: str = Field(..., description="Public UUID da Chave.")
    code: str = Field(..., description="Código identificador da chave (identifier_code).")
    nome: str = Field(..., description="Nome da sala / referência da chave (room_name).")
    bloco: Optional[str] = Field(None, description="Nome do bloco da chave.")
    andar: Optional[str] = Field(None, description="Nome do andar da chave.")
    block_public_id: Optional[str] = Field(None, description="Public UUID do bloco.")
    block_has_floors: Optional[bool] = Field(
        None,
        description="Indica se o bloco vinculado possui andares.",
    )
    floor_public_id: Optional[str] = Field(None, description="Public UUID do andar.")

    model_config = ConfigDict(from_attributes=True)


class CommonStatusOptionResponse(BaseModel):
    """Schema de saída para opções de Status (public_id, code, name e color)."""

    public_id: str = Field(..., description="Public UUID do Status.")
    code: Optional[str] = Field(None, description="Código identificador do Status.")
    name: str = Field(..., description="Nome do Status.")
    color: Optional[str] = Field(None, description="Cor hexadecimal do Status.")

    model_config = ConfigDict(from_attributes=True)


class CommonUserOptionResponse(BaseModel):
    """Schema de saída para opções/consultas rápidas de Usuários no Common."""

    public_id: str = Field(..., description="Public UUID do Usuário.")
    registration_number: str = Field(..., description="Matrícula / identificador do usuário.")
    nome: str = Field(..., description="Nome completo do usuário.")
    document_number: Optional[str] = Field(None, description="CPF / documento do usuário, quando houver.")
    user_type: Optional[str] = Field(None, description="Tipo de usuário (ex: requester, system_user).")
    department_name: Optional[str] = Field(None, description="Nome do departamento/setor, quando houver.")
    job_name: Optional[str] = Field(None, description="Nome do cargo, quando houver.")

    model_config = ConfigDict(from_attributes=True)


class CommonJobOptionResponse(BaseModel):
    """Schema de saída para opções de Cargos (public_id e name)."""

    public_id: str = Field(..., description="Public UUID do Cargo.")
    name: str = Field(..., description="Nome do Cargo.")

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# STANDARDIZED ENVELOPES — RESPONSE PAYLOADS
# ============================================================================

CommonLocationOptionListResponse = APIResponse[List[CommonLocationOptionResponse]]
CommonKeyOptionListResponse = APIResponse[List[CommonKeyOptionResponse]]
CommonStatusOptionListResponse = APIResponse[List[CommonStatusOptionResponse]]
CommonUserOptionListResponse = APIResponse[List[CommonUserOptionResponse]]
CommonJobOptionListResponse = APIResponse[List[CommonJobOptionResponse]]