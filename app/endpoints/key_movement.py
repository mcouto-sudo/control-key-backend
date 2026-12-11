from typing import Optional
from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import require_permission
from app.models.user import User
from app.schemas.key_movement_schema import (
    KeyBoardResponse,
    KeyCheckinRequest,
    KeyCheckoutRequest,
    KeyMovementBatchResponse,
    KeyMovementListResponse,
)
from app.services.key_movement_service import KeyMovementService

router = APIRouter()


@router.get("", response_model=KeyMovementListResponse)
def list_key_movements(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("movements.view")),
):
    service = KeyMovementService(db)
    result = service.list_movements(page=page, page_size=page_size)
    return KeyMovementListResponse(
        success=True,
        message="Movimentações listadas com sucesso.",
        data=result,
    )


@router.get("/board", response_model=KeyBoardResponse)
def get_key_board(
    search: Optional[str] = Query(None),
    status_filter: str = Query("ALL"),
    top_limit: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("movements.view")),
):
    service = KeyMovementService(db)
    result = service.get_board(
        search=search,
        status_filter=status_filter,
        top_limit=top_limit,
    )
    return KeyBoardResponse(
        success=True,
        message="Quadro de chaves carregado com sucesso.",
        data=result,
    )


@router.post(
    "/checkout",
    response_model=KeyMovementBatchResponse,
    status_code=status.HTTP_201_CREATED,
)
def checkout_key(
    payload: KeyCheckoutRequest,
    request: Request,
    db: Session = Depends(get_db),
    operator: User = Depends(require_permission("movements.checkout")),
):
    service = KeyMovementService(db)
    ip = request.client.host if request.client else None
    movements = service.checkout_key(
        payload=payload.data,
        operator=operator,
        ip_address=ip,
    )
    return KeyMovementBatchResponse(
        success=True,
        message=(
            f"{len(movements)} chaves retiradas com sucesso."
            if len(movements) > 1
            else "Retirada de chave registrada com sucesso."
        ),
        data=movements,
    )


@router.patch("/checkin/{key_public_id}", response_model=KeyMovementBatchResponse)
def checkin_key(
    key_public_id: str,
    payload: KeyCheckinRequest,
    request: Request,
    db: Session = Depends(get_db),
    operator: User = Depends(require_permission("movements.checkin")),
):
    service = KeyMovementService(db)
    ip = request.client.host if request.client else None
    movements = service.checkin_key(
        key_public_id=key_public_id,
        payload=payload.data,
        operator=operator,
        ip_address=ip,
    )
    return KeyMovementBatchResponse(
        success=True,
        message=(
            f"{len(movements)} chaves devolvidas com sucesso."
            if len(movements) > 1
            else "Devolução de chave registrada com sucesso."
        ),
        data=movements,
    )