from datetime import datetime
from typing import List, Optional, Union

from fastapi import Query
from pydantic import BaseModel, Field

from app.schemas.base_schema import APIRequest, APIResponse, PaginationMeta


class KeyActiveMovementSummary(BaseModel):
    public_id: str
    checkout_time: datetime
    requester_public_id: str
    requester_name: str
    requester_registration_number: str
    requester_phone: Optional[str] = None


class KeyTableItemResponse(BaseModel):
    """Schema enxuto com apenas os campos exibidos na tabela paginada."""

    public_id: str
    identifier_code: str
    key_number: Optional[str] = None
    room_name: str
    notes: Optional[str] = None
    has_copy: bool = False
    department_name: Optional[str] = None
    block_name: Optional[str] = None
    floor_name: Optional[str] = None
    status_code: Optional[str] = None
    status_name: Optional[str] = None
    status_color: Optional[str] = None


class KeyQrCodeData(BaseModel):
    """Payload leve para o modal Etiqueta da Chave e impressão em lote."""

    public_id: str
    identifier_code: str
    key_number: Optional[str] = None
    room_name: str
    block_name: Optional[str] = None
    floor_name: Optional[str] = None
    qr_code: Optional[str] = None


class KeyBatchQrCodePayload(BaseModel):
    """Payload de entrada para busca de QR Codes de múltiplas chaves em lote."""

    key_public_ids: List[str] = Field(
        ...,
        min_length=1,
        max_length=500,
        description="Lista de public_id das chaves selecionadas para impressão em lote",
    )


class KeyOnlyData(BaseModel):
    """Payload leve para o modal Editar Chave (sem qr_code)."""

    public_id: str
    identifier_code: str
    key_number: Optional[str] = None
    room_name: str
    has_copy: bool = False
    notes: Optional[str] = None
    department_public_id: Optional[str] = None
    block_public_id: Optional[str] = None
    floor_public_id: Optional[str] = None
    status_public_id: Optional[str] = None


class KeyItemResponse(BaseModel):
    public_id: str
    identifier_code: str
    qr_code: Optional[str] = None
    key_number: Optional[str] = None
    room_name: str
    has_copy: bool = False
    notes: Optional[str] = None
    department_public_id: Optional[str] = None
    department_name: Optional[str] = None
    block_public_id: Optional[str] = None
    block_name: Optional[str] = None
    floor_public_id: Optional[str] = None
    floor_name: Optional[str] = None
    status_public_id: Optional[str] = None
    status_code: Optional[str] = None
    status_name: Optional[str] = None
    status_color: Optional[str] = None
    active_movement: Optional[KeyActiveMovementSummary] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class KeyStatsData(BaseModel):
    total: int = 0
    available: int = 0
    checked_out: int = 0
    maintenance: int = 0


def _parse_multi_value_query(
    value: Optional[Union[str, List[str]]],
) -> Optional[List[str]]:
    if value is None:
        return None
    if isinstance(value, str):
        parts = [item.strip() for item in value.split(",") if item.strip()]
        return parts if parts else None
    if isinstance(value, (list, tuple, set)):
        parts = [
            sub.strip()
            for item in value
            for sub in str(item).split(",")
            if sub.strip()
        ]
        return parts if parts else None
    return None


class KeysFilterParams:
    """Dependência de Query Params explícita para o FastAPI extrair todos os filtros da URL."""

    def __init__(
        self,
        search: Optional[str] = Query(
            None,
            description="Busca textual por código identificador, nº da chave ou sala",
        ),
        identifier_code: Optional[str] = Query(
            None,
            description="Filtro por código identificador (único ou múltiplos separados por vírgula)",
        ),
        key_number: Optional[str] = Query(
            None,
            description="Filtro por número físico no claviculário (único ou múltiplos separados por vírgula)",
        ),
        room_name: Optional[str] = Query(
            None,
            description="Filtro por nome da sala ou referência (único ou múltiplos separados por vírgula)",
        ),
        has_copy: Optional[bool] = Query(
            None,
            description="Filtra chaves que possuem ou não cópia reserva",
        ),
        department_public_id: Optional[str] = Query(
            None,
            description="Public ID(s) do setor/departamento (único ou separados por vírgula)",
        ),
        block_public_id: Optional[str] = Query(
            None,
            description="Public ID(s) do bloco (único ou separados por vírgula)",
        ),
        floor_public_id: Optional[str] = Query(
            None,
            description="Public ID(s) do pavimento/andar (único ou separados por vírgula)",
        ),
        status_public_id: Optional[str] = Query(
            None,
            description="Public ID(s) ou nome(s) do status (único ou separados por vírgula)",
        ),
        created_at: Optional[str] = Query(
            None,
            description="Data inicial de criação (YYYY-MM-DD)",
        ),
        created_at_end: Optional[str] = Query(
            None,
            description="Data final de criação (YYYY-MM-DD)",
        ),
        all: bool = Query(
            False,
            description="Quando True, retorna todos os registros correspondentes sem cortar por página",
        ),
        page: int = Query(1, ge=1, description="Número da página"),
        page_size: int = Query(20, ge=1, le=10000, description="Tamanho da página"),
        sort_by: str = Query(
            "identifier_code",
            description="Campo para ordenação",
        ),
        sort_order: str = Query(
            "asc",
            description="Direção da ordenação ('asc' ou 'desc')",
        ),
    ):
        self.search = (
            search.strip() if isinstance(search, str) and search.strip() else None
        )
        self.identifier_code = _parse_multi_value_query(identifier_code)
        self.key_number = _parse_multi_value_query(key_number)
        self.room_name = _parse_multi_value_query(room_name)
        self.has_copy = has_copy
        self.department_public_id = _parse_multi_value_query(department_public_id)
        self.block_public_id = _parse_multi_value_query(block_public_id)
        self.floor_public_id = _parse_multi_value_query(floor_public_id)
        self.status_public_id = _parse_multi_value_query(status_public_id)
        self.created_at = (
            created_at.strip()
            if isinstance(created_at, str) and created_at.strip()
            else None
        )
        self.created_at_end = (
            created_at_end.strip()
            if isinstance(created_at_end, str) and created_at_end.strip()
            else None
        )
        self.all = bool(all)
        self.page = page
        self.page_size = page_size
        self.sort_by = sort_by
        self.sort_order = sort_order


class KeyCreatePayload(BaseModel):
    identifier_code: str = Field(..., min_length=1, max_length=50)
    qr_code: Optional[str] = None
    key_number: Optional[str] = Field(None, max_length=20)
    room_name: str = Field(..., min_length=1, max_length=120)
    has_copy: Optional[bool] = False
    notes: Optional[str] = Field(None, max_length=255)
    department_public_id: Optional[str] = None
    block_public_id: Optional[str] = None
    floor_public_id: Optional[str] = None
    status_public_id: Optional[str] = None


class KeyUpdatePayload(BaseModel):
    identifier_code: Optional[str] = Field(None, min_length=1, max_length=50)
    qr_code: Optional[str] = None
    key_number: Optional[str] = Field(None, max_length=20)
    room_name: Optional[str] = Field(None, min_length=1, max_length=120)
    has_copy: Optional[bool] = None
    notes: Optional[str] = Field(None, max_length=255)
    department_public_id: Optional[str] = None
    block_public_id: Optional[str] = None
    floor_public_id: Optional[str] = None
    status_public_id: Optional[str] = None


class KeysPaginatedData(BaseModel):
    items: List[KeyTableItemResponse]
    pagination: PaginationMeta


# ==========================================
# Envelopes Tipados (Request & Response)
# ==========================================

KeyCreateRequest = APIRequest[KeyCreatePayload]
KeyUpdateRequest = APIRequest[KeyUpdatePayload]
KeyBatchQrCodeRequest = APIRequest[KeyBatchQrCodePayload]

KeyResponse = APIResponse[KeyItemResponse]
KeyOnlyResponse = APIResponse[KeyOnlyData]
KeyQrCodeResponse = APIResponse[KeyQrCodeData]
KeyQrCodeListResponse = APIResponse[List[KeyQrCodeData]]
KeyStatsResponse = APIResponse[KeyStatsData]
KeysPaginatedResponse = APIResponse[KeysPaginatedData]