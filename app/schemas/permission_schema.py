from datetime import datetime
from typing import List, Literal, Optional, Union

from fastapi import Query
from pydantic import BaseModel, Field

from app.schemas.base_schema import APIRequest, APIResponse, PaginationMeta


# ==========================================
# Schemas de Permissões (tb_permissions)
# ==========================================


class PermissionItemResponse(BaseModel):
    public_id: str
    code: str
    name: str
    module: str
    description: Optional[str] = None
    created_at: Optional[datetime] = None


class PermissionModuleGroupResponse(BaseModel):
    module: str
    module_label: str
    permissions: List[PermissionItemResponse]


# ==========================================
# Schemas de Perfis (tb_roles)
# ==========================================


class RoleTableItemResponse(BaseModel):
    """Schema enxuto com os campos exibidos na tabela paginada de perfis."""

    public_id: str
    code: str
    name: str
    description: Optional[str] = None
    is_system: bool = False
    status_public_id: Optional[str] = None
    status_code: Optional[str] = None
    status_name: Optional[str] = None
    status_color: Optional[str] = None
    permissions_count: int = 0
    users_count: int = 0
    permission_codes: List[str] = Field(default_factory=list)
    created_at: Optional[datetime] = None


class RoleOnlyData(BaseModel):
    """Payload leve para o modal Editar Perfil."""

    public_id: str
    code: str
    name: str
    description: Optional[str] = None
    is_system: bool = False
    status_public_id: Optional[str] = None
    permission_codes: List[str] = Field(default_factory=list)


class RoleItemResponse(BaseModel):
    """Detalhes completos do perfil com permissões vinculadas."""

    public_id: str
    code: str
    name: str
    description: Optional[str] = None
    is_system: bool = False
    status_public_id: Optional[str] = None
    status_code: Optional[str] = None
    status_name: Optional[str] = None
    status_color: Optional[str] = None
    users_count: int = 0
    permissions: List[PermissionItemResponse] = Field(default_factory=list)
    permission_codes: List[str] = Field(default_factory=list)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class RoleCreatePayload(BaseModel):
    code: str = Field(..., min_length=1, max_length=50)
    name: str = Field(..., min_length=1, max_length=80)
    description: Optional[str] = Field(None, max_length=255)
    status_public_id: Optional[str] = None
    permission_codes: List[str] = Field(default_factory=list)


class RoleUpdatePayload(BaseModel):
    code: Optional[str] = Field(None, min_length=1, max_length=50)
    name: Optional[str] = Field(None, min_length=1, max_length=80)
    description: Optional[str] = Field(None, max_length=255)
    status_public_id: Optional[str] = None
    permission_codes: Optional[List[str]] = None


# ==========================================
# Schemas de Associação de Telas ao Perfil (tb_role_screens)
# ==========================================


class RoleScreenAssignmentItem(BaseModel):
    """Permite informar status específico por tela quando necessário."""

    screen_public_id: str = Field(..., min_length=1)
    status_public_id: Optional[str] = None
    status_code: Optional[str] = None


class RoleScreensUpdatePayload(BaseModel):
    """
    Recebe screen_public_ids para adicionar ou alterar o status das telas vinculadas ao perfil.
    - screen_public_ids: lista de public_id das telas a adicionar/atualizar.
    - items: lista opcional com status individual por tela.
    - status_public_id / status_code: status aplicado/alterado nas telas informadas (ex.: ACTIVE / INACTIVE).
    - replace: se True, remove vínculos ausentes na lista enviada; se False, apenas adiciona/atualiza.
    """

    screen_public_ids: List[str] = Field(default_factory=list)
    items: List[RoleScreenAssignmentItem] = Field(default_factory=list)
    status_public_id: Optional[str] = None
    status_code: Optional[str] = None
    replace: bool = False


class RoleScreenLinkResponse(BaseModel):
    screen_public_id: str
    screen_code: str
    screen_name: str
    status_public_id: Optional[str] = None
    status_code: Optional[str] = None
    status_name: Optional[str] = None


# ==========================================
# Schemas de Acessos por Usuário do Sistema
# (tb_system_user_roles & tb_system_user_permissions)
# ==========================================


class UserPermissionOverrideItem(BaseModel):
    permission_code: str
    permission_name: Optional[str] = None
    effect: Literal["ALLOW", "DENY"]


class SystemUserAccessTableItemResponse(BaseModel):
    """Schema enxuto com os acessos efetivos de cada operador na tabela."""

    user_public_id: str
    name: str
    email: str
    registration_number: Optional[str] = None
    role_public_id: Optional[str] = None
    role_code: Optional[str] = None
    role_name: Optional[str] = None
    allow_permissions: List[str] = Field(default_factory=list)
    deny_permissions: List[str] = Field(default_factory=list)
    effective_permissions: List[str] = Field(default_factory=list)
    effective_permissions_count: int = 0


class SystemUserAccessDetailResponse(BaseModel):
    """Detalhes completos de perfil e exceções individuais de um operador."""

    user_public_id: str
    name: str
    email: str
    registration_number: Optional[str] = None
    role_public_id: Optional[str] = None
    role_code: Optional[str] = None
    role_name: Optional[str] = None
    role_permission_codes: List[str] = Field(default_factory=list)
    overrides: List[UserPermissionOverrideItem] = Field(default_factory=list)
    allow_permissions: List[str] = Field(default_factory=list)
    deny_permissions: List[str] = Field(default_factory=list)
    effective_permissions: List[str] = Field(default_factory=list)


class SystemUserAccessUpdatePayload(BaseModel):
    """Payload para atribuir perfil e exceções individuais (ALLOW / DENY) ao usuário."""

    role_public_id: Optional[str] = None
    allow_permissions: List[str] = Field(default_factory=list)
    deny_permissions: List[str] = Field(default_factory=list)


class PermissionStatsData(BaseModel):
    total_roles: int = 0
    active_roles: int = 0
    total_permissions: int = 0
    total_assigned_users: int = 0


# ==========================================
# Query Params (Filtros e Paginação)
# ==========================================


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


class RolesFilterParams:
    """Dependência de Query Params explícita para listagem paginada de perfis."""

    def __init__(
        self,
        search: Optional[str] = Query(
            None,
            description="Busca textual por nome, código ou descrição do perfil",
        ),
        code: Optional[str] = Query(
            None,
            description="Filtro por código do perfil (único ou separados por vírgula)",
        ),
        module: Optional[str] = Query(
            None,
            description="Filtra perfis que possuem permissões de determinado módulo",
        ),
        is_system: Optional[bool] = Query(
            None,
            description="Filtra apenas perfis nativos (True) ou personalizados (False)",
        ),
        status_public_id: Optional[str] = Query(
            None,
            description="Public ID(s) ou código(s) do status (único ou separados por vírgula)",
        ),
        all: bool = Query(
            False,
            description="Quando True, retorna todos os registros correspondentes sem cortar por página",
        ),
        page: int = Query(1, ge=1, description="Número da página"),
        page_size: int = Query(20, ge=1, le=10000, description="Tamanho da página"),
        sort_by: str = Query(
            "name",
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
        self.code = _parse_multi_value_query(code)
        self.module = (
            module.strip() if isinstance(module, str) and module.strip() else None
        )
        self.is_system = is_system
        self.status_public_id = _parse_multi_value_query(status_public_id)
        self.all = bool(all)
        self.page = page
        self.page_size = page_size
        self.sort_by = sort_by
        self.sort_order = sort_order


class SystemUserAccessFilterParams:
    """Dependência de Query Params para listagem de operadores e suas permissões."""

    def __init__(
        self,
        search: Optional[str] = Query(
            None,
            description="Busca textual por nome, e-mail ou matrícula do operador",
        ),
        role_public_id: Optional[str] = Query(
            None,
            description="Public ID(s) do perfil vinculado (único ou separados por vírgula)",
        ),
        has_overrides: Optional[bool] = Query(
            None,
            description="Filtra operadores que possuem exceções ALLOW ou DENY",
        ),
        all: bool = Query(
            False,
            description="Quando True, retorna todos os registros correspondentes sem cortar por página",
        ),
        page: int = Query(1, ge=1, description="Número da página"),
        page_size: int = Query(20, ge=1, le=10000, description="Tamanho da página"),
        sort_by: str = Query(
            "name",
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
        self.role_public_id = _parse_multi_value_query(role_public_id)
        self.has_overrides = has_overrides
        self.all = bool(all)
        self.page = page
        self.page_size = page_size
        self.sort_by = sort_by
        self.sort_order = sort_order


# ==========================================
# Paginação e Envelopes Tipados
# ==========================================


class RolesPaginatedData(BaseModel):
    items: List[RoleTableItemResponse]
    pagination: PaginationMeta


class SystemUserAccessPaginatedData(BaseModel):
    items: List[SystemUserAccessTableItemResponse]
    pagination: PaginationMeta


RoleCreateRequest = APIRequest[RoleCreatePayload]
RoleUpdateRequest = APIRequest[RoleUpdatePayload]
RoleScreensUpdateRequest = APIRequest[RoleScreensUpdatePayload]
SystemUserAccessUpdateRequest = APIRequest[SystemUserAccessUpdatePayload]

RoleResponse = APIResponse[RoleItemResponse]
RoleOnlyResponse = APIResponse[RoleOnlyData]
RolesPaginatedResponse = APIResponse[RolesPaginatedData]
RoleScreensUpdateResponse = APIResponse[List[RoleScreenLinkResponse]]

PermissionListResponse = APIResponse[List[PermissionItemResponse]]
PermissionGroupedListResponse = APIResponse[List[PermissionModuleGroupResponse]]

SystemUserAccessResponse = APIResponse[SystemUserAccessDetailResponse]
SystemUserAccessPaginatedResponse = APIResponse[SystemUserAccessPaginatedData]

PermissionStatsResponse = APIResponse[PermissionStatsData]