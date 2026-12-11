from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import require_permission
from app.models.user import User
from app.schemas.base_schema import APIResponse
from app.schemas.permission_schema import (
    PermissionGroupedListResponse,
    PermissionListResponse,
    PermissionStatsData,
    PermissionStatsResponse,
    RoleCreateRequest,
    RoleOnlyResponse,
    RoleResponse,
    RolesFilterParams,
    RolesPaginatedResponse,
    RoleScreensUpdateRequest,
    RoleScreensUpdateResponse,
    RoleUpdateRequest,
    SystemUserAccessFilterParams,
    SystemUserAccessPaginatedResponse,
    SystemUserAccessResponse,
    SystemUserAccessUpdateRequest,
)
from app.services.permission_service import PermissionService
from app.services.screen_service import ScreenService

router = APIRouter()


def get_permission_service(db: Session = Depends(get_db)) -> PermissionService:
    return PermissionService(db)


def get_screen_service(db: Session = Depends(get_db)) -> ScreenService:
    return ScreenService(db)


# ==========================================
# Estatísticas e Catálogo de Permissões
# ==========================================


@router.get(
    "/stats",
    response_model=PermissionStatsResponse,
    status_code=status.HTTP_200_OK,
)
def get_permission_stats(
    service: PermissionService = Depends(get_permission_service),
    _: User = Depends(require_permission("permissions.view")),
) -> PermissionStatsResponse:
    stats = service.get_permission_stats()
    return PermissionStatsResponse(
        success=True,
        message="Estatísticas de permissões recuperadas com sucesso.",
        data=PermissionStatsData(**stats),
    )


@router.get(
    "/catalog",
    response_model=PermissionListResponse,
    status_code=status.HTTP_200_OK,
)
def list_permissions(
    service: PermissionService = Depends(get_permission_service),
    _: User = Depends(require_permission("permissions.view")),
) -> PermissionListResponse:
    items = service.list_permissions()
    return PermissionListResponse(
        success=True,
        message="Catálogo de permissões obtido com sucesso.",
        data=items,
    )


@router.get(
    "/catalog/grouped",
    response_model=PermissionGroupedListResponse,
    status_code=status.HTTP_200_OK,
)
def list_permissions_grouped(
    service: PermissionService = Depends(get_permission_service),
    _: User = Depends(require_permission("permissions.view")),
) -> PermissionGroupedListResponse:
    groups = service.list_permissions_grouped()
    return PermissionGroupedListResponse(
        success=True,
        message="Permissões agrupadas por módulo obtidas com sucesso.",
        data=groups,
    )


# ==========================================
# Perfis de Acesso (Roles)
# ==========================================


@router.get(
    "/roles/search",
    response_model=RolesPaginatedResponse,
    status_code=status.HTTP_200_OK,
)
def search_roles(
    params: RolesFilterParams = Depends(),
    service: PermissionService = Depends(get_permission_service),
    _: User = Depends(require_permission("permissions.view")),
) -> RolesPaginatedResponse:
    try:
        paginated_data = service.search_roles_paginated(params)
        return RolesPaginatedResponse(
            success=True,
            message="Busca de perfis realizada com sucesso.",
            data=paginated_data,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erro interno ao buscar perfis paginados: {str(exc)}",
        ) from exc


@router.get(
    "/roles/{role_public_id}/only",
    response_model=RoleOnlyResponse,
    status_code=status.HTTP_200_OK,
)
def get_role_only(
    role_public_id: str,
    service: PermissionService = Depends(get_permission_service),
    _: User = Depends(require_permission("permissions.view")),
) -> RoleOnlyResponse:
    role_data = service.get_role_only(role_public_id)
    return RoleOnlyResponse(
        success=True,
        message="Dados do perfil obtidos com sucesso.",
        data=role_data,
    )


@router.get(
    "/roles/{role_public_id}",
    response_model=RoleResponse,
    status_code=status.HTTP_200_OK,
)
def get_role(
    role_public_id: str,
    service: PermissionService = Depends(get_permission_service),
    _: User = Depends(require_permission("permissions.view")),
) -> RoleResponse:
    role = service.get_role(role_public_id)
    return RoleResponse(
        success=True,
        message="Perfil obtido com sucesso.",
        data=role,
    )


@router.post(
    "/roles",
    response_model=RoleResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_role(
    payload: RoleCreateRequest,
    request: Request,
    service: PermissionService = Depends(get_permission_service),
    operator: User = Depends(require_permission("permissions.manage")),
) -> RoleResponse:
    ip = request.client.host if request.client else None
    role = service.create_role(
        payload=payload.data,
        operator=operator,
        ip_address=ip,
    )
    return RoleResponse(
        success=True,
        message="Perfil de acesso criado com sucesso.",
        data=role,
    )


@router.patch(
    "/roles/{role_public_id}",
    response_model=RoleResponse,
    status_code=status.HTTP_200_OK,
)
def update_role(
    role_public_id: str,
    payload: RoleUpdateRequest,
    request: Request,
    service: PermissionService = Depends(get_permission_service),
    operator: User = Depends(require_permission("permissions.manage")),
) -> RoleResponse:
    ip = request.client.host if request.client else None
    role = service.update_role(
        role_public_id=role_public_id,
        payload=payload.data,
        operator=operator,
        ip_address=ip,
    )
    return RoleResponse(
        success=True,
        message="Perfil de acesso atualizado com sucesso.",
        data=role,
    )


@router.put(
    "/roles/{role_public_id}/screens",
    response_model=RoleScreensUpdateResponse,
    status_code=status.HTTP_200_OK,
)
def update_role_screens(
    role_public_id: str,
    payload: RoleScreensUpdateRequest,
    request: Request,
    screen_service: ScreenService = Depends(get_screen_service),
    operator: User = Depends(require_permission("permissions.manage")),
) -> RoleScreensUpdateResponse:
    """Adiciona telas ao perfil via screen_public_ids ou altera o status das associações."""
    ip = request.client.host if request.client else None
    items = screen_service.assign_role_screens_by_public_ids(
        role_public_id=role_public_id,
        screen_public_ids=payload.data.screen_public_ids,
        items=payload.data.items,
        status_public_id=payload.data.status_public_id,
        status_code=payload.data.status_code,
        replace=payload.data.replace,
        operator=operator,
        ip_address=ip,
    )
    return RoleScreensUpdateResponse(
        success=True,
        message="Telas do perfil atualizadas com sucesso.",
        data=items,
    )


@router.delete(
    "/roles/{role_public_id}",
    response_model=APIResponse[None],
    status_code=status.HTTP_200_OK,
)
def delete_role(
    role_public_id: str,
    request: Request,
    service: PermissionService = Depends(get_permission_service),
    operator: User = Depends(require_permission("permissions.manage")),
) -> APIResponse[None]:
    ip = request.client.host if request.client else None
    service.delete_role(
        role_public_id=role_public_id,
        operator=operator,
        ip_address=ip,
    )
    return APIResponse(
        success=True,
        message="Perfil de acesso removido com sucesso.",
        data=None,
    )


# ==========================================
# Acessos e Exceções por Usuário do Sistema
# ==========================================


@router.get(
    "/users/search",
    response_model=SystemUserAccessPaginatedResponse,
    status_code=status.HTTP_200_OK,
)
def search_user_accesses(
    params: SystemUserAccessFilterParams = Depends(),
    service: PermissionService = Depends(get_permission_service),
    _: User = Depends(require_permission("permissions.view")),
) -> SystemUserAccessPaginatedResponse:
    try:
        paginated_data = service.search_user_accesses_paginated(params)
        return SystemUserAccessPaginatedResponse(
            success=True,
            message="Busca de acessos de usuários realizada com sucesso.",
            data=paginated_data,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erro interno ao buscar acessos de usuários: {str(exc)}",
        ) from exc


@router.get(
    "/users/{user_public_id}",
    response_model=SystemUserAccessResponse,
    status_code=status.HTTP_200_OK,
)
def get_user_access(
    user_public_id: str,
    service: PermissionService = Depends(get_permission_service),
    _: User = Depends(require_permission("permissions.view")),
) -> SystemUserAccessResponse:
    access = service.get_user_access(user_public_id)
    return SystemUserAccessResponse(
        success=True,
        message="Permissões do usuário obtidas com sucesso.",
        data=access,
    )


@router.patch(
    "/users/{user_public_id}",
    response_model=SystemUserAccessResponse,
    status_code=status.HTTP_200_OK,
)
def update_user_access(
    user_public_id: str,
    payload: SystemUserAccessUpdateRequest,
    request: Request,
    service: PermissionService = Depends(get_permission_service),
    operator: User = Depends(require_permission("permissions.manage")),
) -> SystemUserAccessResponse:
    ip = request.client.host if request.client else None
    access = service.update_user_access(
        user_public_id=user_public_id,
        payload=payload.data,
        operator=operator,
        ip_address=ip,
    )
    return SystemUserAccessResponse(
        success=True,
        message="Permissões do usuário atualizadas com sucesso.",
        data=access,
    )