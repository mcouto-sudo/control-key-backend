from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import require_any_permission, require_permission
from app.models.user import User
from app.schemas.base_schema import APIResponse
from app.schemas.key_schema import (
    KeyBatchQrCodeRequest,
    KeyCreateRequest,
    KeyOnlyResponse,
    KeyQrCodeListResponse,
    KeyQrCodeResponse,
    KeyResponse,
    KeyStatsData,
    KeyStatsResponse,
    KeyUpdateRequest,
    KeysFilterParams,
    KeysPaginatedResponse,
)
from app.services.key_service import KeyService

router = APIRouter()


def get_key_service(db: Session = Depends(get_db)) -> KeyService:
    return KeyService(db)


@router.get(
    "/search",
    response_model=KeysPaginatedResponse,
    status_code=status.HTTP_200_OK,
)
def search_keys(
    params: KeysFilterParams = Depends(),
    service: KeyService = Depends(get_key_service),
    _: User = Depends(require_any_permission("keys.view", "movements.view")),
) -> KeysPaginatedResponse:
    try:
        paginated_data = service.search_keys_paginated(params)
        return KeysPaginatedResponse(
            success=True,
            message="Busca de chaves realizada com sucesso.",
            data=paginated_data,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erro interno ao buscar chaves paginadas: {str(exc)}",
        ) from exc


@router.get(
    "/stats",
    response_model=KeyStatsResponse,
    status_code=status.HTTP_200_OK,
)
def get_key_stats(
    service: KeyService = Depends(get_key_service),
    _: User = Depends(require_permission("keys.view")),
) -> KeyStatsResponse:
    stats = service.get_key_stats()
    return KeyStatsResponse(
        success=True,
        message="Estatísticas de chaves recuperadas com sucesso.",
        data=KeyStatsData(**stats),
    )


@router.post(
    "/qrcodes/batch",
    response_model=KeyQrCodeListResponse,
    status_code=status.HTTP_200_OK,
)
def get_keys_qrcodes_batch(
    payload: KeyBatchQrCodeRequest,
    service: KeyService = Depends(get_key_service),
    _: User = Depends(require_permission("keys.view")),
) -> KeyQrCodeListResponse:
    try:
        items = service.get_keys_qrcodes_batch(payload.data.key_public_ids)
        return KeyQrCodeListResponse(
            success=True,
            message=f"{len(items)} QR Code(s) de chave obtidos com sucesso.",
            data=items,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erro interno ao obter QR Codes em lote: {str(exc)}",
        ) from exc


@router.get(
    "/{key_public_id}/qrcode",
    response_model=KeyQrCodeResponse,
    status_code=status.HTTP_200_OK,
)
def get_key_qrcode(
    key_public_id: str,
    service: KeyService = Depends(get_key_service),
    _: User = Depends(require_permission("keys.view")),
) -> KeyQrCodeResponse:
    qr_data = service.get_key_qrcode(key_public_id)
    return KeyQrCodeResponse(
        success=True,
        message="QR Code da chave obtido com sucesso.",
        data=qr_data,
    )


@router.get(
    "/{key_public_id}/only",
    response_model=KeyOnlyResponse,
    status_code=status.HTTP_200_OK,
)
def get_key_only(
    key_public_id: str,
    service: KeyService = Depends(get_key_service),
    _: User = Depends(require_permission("keys.view")),
) -> KeyOnlyResponse:
    key_data = service.get_key_only(key_public_id)
    return KeyOnlyResponse(
        success=True,
        message="Dados da chave obtidos com sucesso.",
        data=key_data,
    )


@router.get(
    "/{key_public_id}",
    response_model=KeyResponse,
    status_code=status.HTTP_200_OK,
)
def get_key(
    key_public_id: str,
    service: KeyService = Depends(get_key_service),
    _: User = Depends(require_permission("keys.view")),
) -> KeyResponse:
    key = service.get_key(key_public_id)
    return KeyResponse(
        success=True,
        message="Chave obtida com sucesso.",
        data=key,
    )


@router.post("", response_model=KeyResponse, status_code=status.HTTP_201_CREATED)
def create_key(
    payload: KeyCreateRequest,
    request: Request,
    service: KeyService = Depends(get_key_service),
    operator: User = Depends(require_permission("keys.create")),
) -> KeyResponse:
    ip = request.client.host if request.client else None
    key = service.create_key(
        payload=payload.data,
        operator=operator,
        ip_address=ip,
    )
    return KeyResponse(
        success=True,
        message="Chave cadastrada com sucesso.",
        data=key,
    )


@router.patch(
    "/{key_public_id}",
    response_model=KeyResponse,
    status_code=status.HTTP_200_OK,
)
def update_key(
    key_public_id: str,
    payload: KeyUpdateRequest,
    request: Request,
    service: KeyService = Depends(get_key_service),
    operator: User = Depends(require_permission("keys.update")),
) -> KeyResponse:
    ip = request.client.host if request.client else None
    key = service.update_key(
        key_public_id=key_public_id,
        payload=payload.data,
        operator=operator,
        ip_address=ip,
    )
    return KeyResponse(
        success=True,
        message="Chave atualizada com sucesso.",
        data=key,
    )


@router.delete(
    "/{key_public_id}",
    response_model=APIResponse[None],
    status_code=status.HTTP_200_OK,
)
def delete_key(
    key_public_id: str,
    request: Request,
    service: KeyService = Depends(get_key_service),
    operator: User = Depends(require_permission("keys.delete")),
) -> APIResponse[None]:
    ip = request.client.host if request.client else None
    service.delete_key(
        key_public_id=key_public_id,
        operator=operator,
        ip_address=ip,
    )
    return APIResponse(
        success=True,
        message="Chave removida com sucesso.",
        data=None,
    )