from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field

from app.schemas.base_schema import APIRequest, APIResponse, PaginationMeta


class JobItemResponse(BaseModel):
    public_id: str
    name: str
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class RequesterProfilePayload(BaseModel):
    job_public_id: Optional[str] = None
    department_public_id: Optional[str] = None
    document_number: Optional[str] = Field(None, max_length=20)
    phone: Optional[str] = Field(None, max_length=20)


class SystemUserProfilePayload(BaseModel):
    email: str = Field(..., max_length=100)
    role: Literal["operator", "admin"] = "operator"


class UserCreatePayload(BaseModel):
    registration_number: Optional[str] = Field(None, max_length=20)
    name: str = Field(..., min_length=1, max_length=100)
    user_type: Literal["system_user", "requester"] = "requester"
    status_public_id: Optional[str] = None
    requester: Optional[RequesterProfilePayload] = None
    system_user: Optional[SystemUserProfilePayload] = None


class UserUpdatePayload(BaseModel):
    registration_number: Optional[str] = Field(None, max_length=20)
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    status_public_id: Optional[str] = None
    requester: Optional[RequesterProfilePayload] = None
    system_user: Optional[SystemUserProfilePayload] = None


class UserTableItemResponse(BaseModel):
    """Item enxuto retornado na listagem paginada da tabela (sem qr_code)."""

    public_id: str
    registration_number: Optional[str] = None
    name: str
    user_type: str
    status_name: Optional[str] = None
    job_name: Optional[str] = None
    department_name: Optional[str] = None
    document_number: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    role: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class UserQrCodeData(BaseModel):
    """Dados mínimos para exibição/impressão do QR Code do usuário."""

    public_id: str
    registration_number: Optional[str] = None
    name: str
    job_name: Optional[str] = None
    department_name: Optional[str] = None
    qr_code: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class UserOnlyData(BaseModel):
    """Dados essenciais para preenchimento do formulário de edição (sem qr_code)."""

    public_id: str
    registration_number: Optional[str] = None
    name: str
    user_type: str
    status_public_id: Optional[str] = None
    job_public_id: Optional[str] = None
    department_public_id: Optional[str] = None
    document_number: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    role: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class UserItemResponse(BaseModel):
    """Item completo (GET /users/{public_id}, POST /users, PATCH /users/{public_id})."""

    public_id: str
    registration_number: Optional[str] = None
    name: str
    user_type: str
    status_public_id: Optional[str] = None
    status_name: Optional[str] = None
    job_public_id: Optional[str] = None
    job_name: Optional[str] = None
    department_public_id: Optional[str] = None
    department_name: Optional[str] = None
    document_number: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    role: Optional[str] = None
    qr_code: Optional[str] = None
    last_login: Optional[datetime] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class UserPaginatedResponse(BaseModel):
    items: list[UserTableItemResponse]
    pagination: PaginationMeta


class UserStatsData(BaseModel):
    total_registered: int
    with_active_keys: int
    without_pending_keys: int
    active_departments: int


JobListResponse = APIResponse[list[JobItemResponse]]
UserCreateRequest = APIRequest[UserCreatePayload]
UserUpdateRequest = APIRequest[UserUpdatePayload]
UserResponse = APIResponse[UserItemResponse]
UserQrCodeResponse = APIResponse[UserQrCodeData]
UserOnlyResponse = APIResponse[UserOnlyData]
UserListResponse = APIResponse[UserPaginatedResponse]
UserStatsResponse = APIResponse[UserStatsData]