from datetime import datetime
from typing import List, Optional, Union

from pydantic import BaseModel, Field, model_validator

from app.schemas.base_schema import APIRequest, APIResponse, PaginationMeta


class MovementKeySummary(BaseModel):
    public_id: str
    identifier_code: str
    room_name: str
    block_name: Optional[str] = None
    floor_name: Optional[str] = None
    department_name: Optional[str] = None


class MovementUserSummary(BaseModel):
    public_id: str
    registration_number: str
    name: str
    phone: Optional[str] = None
    department_name: Optional[str] = None


def _normalize_key_ids(
    single_id: Optional[Union[str, List[str]]],
    multi_ids: Optional[List[str]],
) -> List[str]:
    normalized: List[str] = []

    if isinstance(single_id, str):
        clean = single_id.strip()
        if clean:
            normalized.append(clean)
    elif isinstance(single_id, list):
        for item in single_id:
            clean = str(item).strip()
            if clean and clean not in normalized:
                normalized.append(clean)

    if multi_ids:
        for item in multi_ids:
            clean = str(item).strip()
            if clean and clean not in normalized:
                normalized.append(clean)

    return normalized


class KeyCheckoutCreatePayload(BaseModel):
    key_public_id: Optional[Union[str, List[str]]] = Field(
        None,
        description="Public ID de uma chave ou lista de chaves (retrocompatibilidade)",
    )
    key_public_ids: Optional[List[str]] = Field(
        None,
        description="Lista de public_ids das chaves selecionadas no multiselect para retirada",
    )
    requester_user_public_id: str
    notes: Optional[str] = None

    @model_validator(mode="after")
    def validate_and_normalize_keys(self) -> "KeyCheckoutCreatePayload":
        ids = _normalize_key_ids(self.key_public_id, self.key_public_ids)
        if not ids:
            raise ValueError(
                "Informe pelo menos uma chave em 'key_public_id' ou 'key_public_ids'."
            )
        self.key_public_ids = ids
        self.key_public_id = ids[0]
        return self


class KeyCheckinUpdatePayload(BaseModel):
    key_public_id: Optional[Union[str, List[str]]] = Field(
        None,
        description="Opcional quando passado na rota; aceita ID único ou lista de chaves",
    )
    key_public_ids: Optional[List[str]] = Field(
        None,
        description="Lista de public_ids das chaves selecionadas no multiselect para devolução em lote",
    )
    return_user_public_id: str
    notes: Optional[str] = None

    @model_validator(mode="after")
    def normalize_keys(self) -> "KeyCheckinUpdatePayload":
        ids = _normalize_key_ids(self.key_public_id, self.key_public_ids)
        self.key_public_ids = ids
        self.key_public_id = ids[0] if ids else None
        return self


class KeyMovementItemResponse(BaseModel):
    public_id: str
    key_public_id: str
    key: Optional[MovementKeySummary] = None
    checkout_time: datetime
    requester_user_public_id: str
    requester_user: Optional[MovementUserSummary] = None
    operator_user_public_id: str
    operator_user: Optional[MovementUserSummary] = None
    checkin_time: Optional[datetime] = None
    return_user_public_id: Optional[str] = None
    return_user: Optional[MovementUserSummary] = None
    return_operator_user_public_id: Optional[str] = None
    return_operator_user: Optional[MovementUserSummary] = None
    status_public_id: Optional[str] = None
    status_code: Optional[str] = None
    status_name: Optional[str] = None
    status_color: Optional[str] = None
    notes: Optional[str] = None


class KeyMovementPaginatedResponse(BaseModel):
    items: list[KeyMovementItemResponse]
    pagination: PaginationMeta


# ==========================================
# Quadro de Chaves (Picked / Most Picked)
# ==========================================


class BoardActiveMovementSummary(BaseModel):
    public_id: str
    checkout_time: str
    requester_public_id: str
    requester_name: str
    requester_registration_number: str
    requester_phone: Optional[str] = None


class BoardKeyItemResponse(BaseModel):
    public_id: str
    identifier_code: str
    key_number: Optional[str] = None
    room_name: str
    has_copy: bool = False
    block_public_id: Optional[str] = None
    block_name: Optional[str] = None
    floor_public_id: Optional[str] = None
    floor_name: Optional[str] = None
    department_public_id: Optional[str] = None
    department_name: Optional[str] = None
    status_public_id: Optional[str] = None
    status_code: Optional[str] = None
    status_name: Optional[str] = None
    status_color: Optional[str] = None
    notes: Optional[str] = None
    pickup_count: int = 0
    is_currently_picked: bool = False
    is_most_picked: bool = False
    active_movement: Optional[BoardActiveMovementSummary] = None


class KeyBoardOverviewResponse(BaseModel):
    currently_picked_keys: List[BoardKeyItemResponse]
    most_picked_keys: List[BoardKeyItemResponse]
    keys: List[BoardKeyItemResponse]


# ==========================================
# Envelopes Tipados (Request & Response)
# ==========================================

KeyCheckoutRequest = APIRequest[KeyCheckoutCreatePayload]
KeyCheckinRequest = APIRequest[KeyCheckinUpdatePayload]

KeyMovementResponse = APIResponse[KeyMovementItemResponse]
KeyMovementBatchResponse = APIResponse[List[KeyMovementItemResponse]]
KeyMovementListResponse = APIResponse[KeyMovementPaginatedResponse]
KeyBoardResponse = APIResponse[KeyBoardOverviewResponse]