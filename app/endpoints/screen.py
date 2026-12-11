from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import require_permission
from app.core.sso import get_current_operator
from app.models.user import User
from app.schemas.screen_schema import (
    RoleScreensUpdateRequest,
    ScreenCodeListResponse,
    ScreenCreateRequest,
    ScreenMenuTreeResponse,
    ScreenModuleGroupListResponse,
    ScreenResponse,
    ScreenUpdateRequest,
    UserEffectiveScreensResponse,
    UserScreensUpdateRequest,
)
from app.services.screen_service import ScreenService

router = APIRouter()


@router.get(
    "",
    response_model=ScreenModuleGroupListResponse,
    status_code=status.HTTP_200_OK,
)
def list_screens(
    include_inactive: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("permissions.view")),
) -> ScreenModuleGroupListResponse:
    """Lista todas as telas cadastradas agrupadas por módulo."""
    service = ScreenService(db)
    data = service.list_screens_grouped(include_inactive=include_inactive)
    return ScreenModuleGroupListResponse(
        success=True,
        message="Telas listadas com sucesso.",
        data=data,
    )


@router.get(
    "/me",
    response_model=ScreenMenuTreeResponse,
    status_code=status.HTTP_200_OK,
)
def get_my_screens(
    db: Session = Depends(get_db),
    operator: User = Depends(get_current_operator),
) -> ScreenMenuTreeResponse:
    """Retorna a árvore hierárquica de telas permitidas ao operador logado."""
    service = ScreenService(db)
    data = service.get_my_menu_tree(operator=operator)
    return ScreenMenuTreeResponse(
        success=True,
        message="Menu de telas recuperado com sucesso.",
        data=data,
    )


@router.post(
    "",
    response_model=ScreenResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_screen(
    payload: ScreenCreateRequest,
    db: Session = Depends(get_db),
    operator: User = Depends(require_permission("permissions.manage")),
) -> ScreenResponse:
    """Cadastra uma nova tela no sistema."""
    service = ScreenService(db)
    item = service.create_screen(payload=payload.data, operator=operator)
    return ScreenResponse(
        success=True,
        message="Tela cadastrada com sucesso.",
        data=item,
    )


@router.patch(
    "/{screen_public_id}",
    response_model=ScreenResponse,
    status_code=status.HTTP_200_OK,
)
def update_screen(
    screen_public_id: str,
    payload: ScreenUpdateRequest,
    db: Session = Depends(get_db),
    operator: User = Depends(require_permission("permissions.manage")),
) -> ScreenResponse:
    """Atualiza os metadados, rota ou permissão de uma tela."""
    service = ScreenService(db)
    item = service.update_screen(
        screen_public_id=screen_public_id,
        payload=payload.data,
        operator=operator,
    )
    return ScreenResponse(
        success=True,
        message="Tela atualizada com sucesso.",
        data=item,
    )


@router.get(
    "/roles/{role_public_id}",
    response_model=ScreenCodeListResponse,
    status_code=status.HTTP_200_OK,
)
def get_role_screens(
    role_public_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("permissions.view")),
) -> ScreenCodeListResponse:
    """Lista os códigos das telas associadas a um perfil de acesso."""
    service = ScreenService(db)
    codes = service.get_role_screens(role_public_id=role_public_id)
    return ScreenCodeListResponse(
        success=True,
        message="Telas do perfil recuperadas com sucesso.",
        data=codes,
    )


@router.put(
    "/roles/{role_public_id}",
    response_model=ScreenCodeListResponse,
    status_code=status.HTTP_200_OK,
)
def update_role_screens(
    role_public_id: str,
    payload: RoleScreensUpdateRequest,
    db: Session = Depends(get_db),
    operator: User = Depends(require_permission("permissions.manage")),
) -> ScreenCodeListResponse:
    """Sincroniza as telas permitidas para um perfil de acesso."""
    service = ScreenService(db)
    codes = service.sync_role_screens(
        role_public_id=role_public_id,
        screen_codes=payload.data.screen_codes,
        operator=operator,
    )
    return ScreenCodeListResponse(
        success=True,
        message="Telas do perfil atualizadas com sucesso.",
        data=codes,
    )


@router.get(
    "/users/{user_public_id}",
    response_model=UserEffectiveScreensResponse,
    status_code=status.HTTP_200_OK,
)
def get_user_screens(
    user_public_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("permissions.view")),
) -> UserEffectiveScreensResponse:
    """Consulta telas herdadas, exceções (ALLOW/DENY) e árvore efetiva de um operador."""
    service = ScreenService(db)
    data = service.get_user_effective_screens(user_public_id=user_public_id)
    return UserEffectiveScreensResponse(
        success=True,
        message="Acessos de telas do operador recuperados com sucesso.",
        data=data,
    )


@router.put(
    "/users/{user_public_id}",
    response_model=UserEffectiveScreensResponse,
    status_code=status.HTTP_200_OK,
)
def update_user_screens(
    user_public_id: str,
    payload: UserScreensUpdateRequest,
    db: Session = Depends(get_db),
    operator: User = Depends(require_permission("permissions.manage")),
) -> UserEffectiveScreensResponse:
    """Sincroniza exceções individuais (ALLOW/DENY) de telas de um operador."""
    service = ScreenService(db)
    data = service.sync_user_screens(
        user_public_id=user_public_id,
        allow_screens=payload.data.allow_screens,
        deny_screens=payload.data.deny_screens,
        operator=operator,
    )
    return UserEffectiveScreensResponse(
        success=True,
        message="Exceções de telas do operador atualizadas com sucesso.",
        data=data,
    )