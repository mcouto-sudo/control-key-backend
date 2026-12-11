from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field
from app.schemas.base_schema import APIResponse


# ============================================================================
# Schemas Base e Itens de Tela (tb_screens)
# ============================================================================
class ScreenBase(BaseModel):
    code: str = Field(..., max_length=80, examples=["permissions_roles"])
    name: str = Field(..., max_length=100, examples=["Perfis de Acesso"])
    route: str = Field(..., max_length=150, examples=["/permissions/roles"])
    icon: Optional[str] = Field(default=None, max_length=60, examples=["LuShield"])
    module: str = Field(..., max_length=50, examples=["permissions"])
    sort_order: int = Field(default=0, ge=0)
    is_visible: bool = Field(default=True)


class ScreenCreatePayload(ScreenBase):
    parent_public_id: Optional[str] = None
    permission_code: Optional[str] = None
    status_public_id: Optional[str] = None


class ScreenUpdatePayload(BaseModel):
    code: Optional[str] = Field(default=None, max_length=80)
    name: Optional[str] = Field(default=None, max_length=100)
    route: Optional[str] = Field(default=None, max_length=150)
    icon: Optional[str] = Field(default=None, max_length=60)
    module: Optional[str] = Field(default=None, max_length=50)
    parent_public_id: Optional[str] = None
    permission_code: Optional[str] = None
    sort_order: Optional[int] = Field(default=None, ge=0)
    is_visible: Optional[bool] = None
    status_public_id: Optional[str] = None


class ScreenCreateRequest(BaseModel):
    data: ScreenCreatePayload


class ScreenUpdateRequest(BaseModel):
    data: ScreenUpdatePayload


class ScreenItemResponse(ScreenBase):
    model_config = ConfigDict(from_attributes=True)

    public_id: str
    parent_public_id: Optional[str] = None
    permission_code: Optional[str] = None
    status_public_id: Optional[str] = None
    status_code: Optional[str] = None
    status_name: Optional[str] = None
    status_color: Optional[str] = None
    created_at: Optional[datetime] = None


class ScreenModuleGroupResponse(BaseModel):
    module: str
    module_label: str
    screens: List[ScreenItemResponse]


# ============================================================================
# Árvore de Navegação (Menu Lateral / Header)
# ============================================================================
class ScreenMenuNodeResponse(BaseModel):
    public_id: str
    code: str
    name: str
    route: str
    icon: Optional[str] = None
    module: str
    sort_order: int
    is_visible: bool
    permission_code: Optional[str] = None
    children: List["ScreenMenuNodeResponse"] = Field(default_factory=list)


ScreenMenuNodeResponse.model_rebuild()


# ============================================================================
# Vínculo Perfis x Telas e Exceções por Operador
# ============================================================================
class RoleScreensUpdatePayload(BaseModel):
    screen_codes: List[str] = Field(default_factory=list)


class RoleScreensUpdateRequest(BaseModel):
    data: RoleScreensUpdatePayload


class UserScreensUpdatePayload(BaseModel):
    allow_screens: List[str] = Field(default_factory=list)
    deny_screens: List[str] = Field(default_factory=list)


class UserScreensUpdateRequest(BaseModel):
    data: UserScreensUpdatePayload


class UserEffectiveScreensData(BaseModel):
    user_public_id: str
    role_screen_codes: List[str] = Field(default_factory=list)
    allow_screens: List[str] = Field(default_factory=list)
    deny_screens: List[str] = Field(default_factory=list)
    effective_screen_codes: List[str] = Field(default_factory=list)
    menu_tree: List[ScreenMenuNodeResponse] = Field(default_factory=list)


# ============================================================================
# Envelopes Padronizados (APIResponse)
# ============================================================================
ScreenResponse = APIResponse[ScreenItemResponse]
ScreenModuleGroupListResponse = APIResponse[List[ScreenModuleGroupResponse]]
ScreenMenuTreeResponse = APIResponse[List[ScreenMenuNodeResponse]]
ScreenCodeListResponse = APIResponse[List[str]]
UserEffectiveScreensResponse = APIResponse[UserEffectiveScreensData]