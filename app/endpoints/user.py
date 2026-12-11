from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import require_any_permission, require_permission
from app.models.user import User
from app.schemas.user_schema import (
    UserCreateRequest,
    UserListResponse,
    UserOnlyResponse,
    UserQrCodeResponse,
    UserResponse,
    UserStatsData,
    UserStatsResponse,
    UserUpdateRequest,
)
from app.services.user_service import UserService

router = APIRouter()


@router.get("", response_model=UserListResponse)
def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str | None = Query(None),
    user_type: str | None = Query(None),
    department_public_id: str | None = Query(None),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("collaborators.view")),
):
    service = UserService(db)
    result = service.list_users(
        page=page,
        page_size=page_size,
        search=search,
        user_type=user_type,
        department_public_id=department_public_id,
    )
    return UserListResponse(
        success=True,
        message="Usuários listados com sucesso.",
        data=result,
    )


@router.get("/stats", response_model=UserStatsResponse)
def get_user_stats(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("collaborators.view")),
):
    service = UserService(db)
    stats = service.get_user_stats()
    return UserStatsResponse(
        success=True,
        message="Estatísticas de colaboradores recuperadas com sucesso.",
        data=UserStatsData(**stats),
    )


@router.post("/sync-sso")
def sync_users_from_sso(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("collaborators.create")),
):
    service = UserService(db)
    summary = service.sync_all_from_sso()
    return {
        "success": True,
        "message": f"Sincronização concluída: {summary['created']} novos colaboradores importados.",
        "data": summary,
    }


@router.get("/lookup-by-registration/{registration_number}", response_model=UserResponse)
def lookup_or_register_by_registration(
    registration_number: str,
    db: Session = Depends(get_db),
    _: User = Depends(
        require_any_permission("collaborators.view", "movements.checkout", "movements.checkin")
    ),
):
    service = UserService(db)
    item = service.find_or_provision_by_registration(
        registration_number=registration_number
    )
    return UserResponse(
        success=True,
        message="Usuário localizado com sucesso.",
        data=item,
    )


@router.get("/{user_public_id}/qrcode", response_model=UserQrCodeResponse)
def get_user_qrcode(
    user_public_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("collaborators.view")),
):
    service = UserService(db)
    item = service.get_user_qrcode(user_public_id=user_public_id)
    return UserQrCodeResponse(
        success=True,
        message="QR Code do usuário recuperado com sucesso.",
        data=item,
    )


@router.get("/{user_public_id}/only", response_model=UserOnlyResponse)
def get_user_only(
    user_public_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("collaborators.view")),
):
    service = UserService(db)
    item = service.get_user_only(user_public_id=user_public_id)
    return UserOnlyResponse(
        success=True,
        message="Dados do usuário recuperados com sucesso.",
        data=item,
    )


@router.get("/{user_public_id}", response_model=UserResponse)
def get_user(
    user_public_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("collaborators.view")),
):
    service = UserService(db)
    item = service.get_user_by_public_id(user_public_id=user_public_id)
    return UserResponse(
        success=True,
        message="Usuário recuperado com sucesso.",
        data=item,
    )


@router.post("", response_model=UserResponse)
def create_user(
    payload: UserCreateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("collaborators.create")),
):
    service = UserService(db)
    item = service.create_user(payload=payload.data)
    return UserResponse(
        success=True,
        message="Usuário cadastrado com sucesso.",
        data=item,
    )


@router.patch("/{user_public_id}", response_model=UserResponse)
def update_user(
    user_public_id: str,
    payload: UserUpdateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("collaborators.update")),
):
    service = UserService(db)
    item = service.update_user(user_public_id=user_public_id, payload=payload.data)
    return UserResponse(
        success=True,
        message="Usuário atualizado com sucesso.",
        data=item,
    )


@router.delete("/{user_public_id}")
def delete_user(
    user_public_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("collaborators.delete")),
):
    service = UserService(db)
    service.delete_user(user_public_id=user_public_id)
    return {
        "success": True,
        "message": "Usuário removido com sucesso.",
        "data": None,
    }