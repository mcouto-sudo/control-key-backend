from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.sso import get_current_operator
from app.models.user import User
from app.schemas.base_schema import APIResponse
from app.schemas.common_schema import (
    CommonJobOptionListResponse,
    CommonKeyOptionListResponse,
    CommonLocationOptionListResponse,
    CommonStatusOptionListResponse,
    CommonUserOptionListResponse,
)
from app.services.common_service import CommonService

router = APIRouter()


def get_common_service(db: Session = Depends(get_db)) -> CommonService:
    return CommonService(db)


@router.get(
    "/keys",
    response_model=CommonKeyOptionListResponse,
    status_code=status.HTTP_200_OK,
)
def get_common_keys(
    common_service: CommonService = Depends(get_common_service),
    _: User = Depends(get_current_operator),
) -> CommonKeyOptionListResponse:
    """Endpoint reutilizável para listar chaves (code, nome, bloco e andar)."""
    keys = common_service.get_keys_options()
    return APIResponse(
        success=True,
        message="Chaves recuperadas com sucesso.",
        data=keys,
    )


@router.get(
    "/blocks",
    response_model=CommonLocationOptionListResponse,
    status_code=status.HTTP_200_OK,
)
def get_common_blocks(
    common_service: CommonService = Depends(get_common_service),
    _: User = Depends(get_current_operator),
) -> CommonLocationOptionListResponse:
    """Endpoint reutilizável para listar blocos (public_id, nome e has_floors)."""
    blocks = common_service.get_blocks_options()
    return APIResponse(
        success=True,
        message="Blocos recuperados com sucesso.",
        data=blocks,
    )


@router.get(
    "/floors",
    response_model=CommonLocationOptionListResponse,
    status_code=status.HTTP_200_OK,
)
def get_common_floors(
    block_public_id: Optional[str] = Query(
        None, description="Filtra os andares vinculados a um bloco (public_id)"
    ),
    common_service: CommonService = Depends(get_common_service),
    _: User = Depends(get_current_operator),
) -> CommonLocationOptionListResponse:
    """Endpoint reutilizável para listar andares (public_id e nome)."""
    floors = common_service.get_floors_options(block_public_id=block_public_id)
    return APIResponse(
        success=True,
        message="Andares recuperados com sucesso.",
        data=floors,
    )


@router.get(
    "/statuses",
    response_model=CommonStatusOptionListResponse,
    status_code=status.HTTP_200_OK,
)
def get_common_statuses(
    entity: Optional[str] = Query(
        None, description="Filtro opcional por entidade (ex: KEY, BLOCK, FLOOR)"
    ),
    common_service: CommonService = Depends(get_common_service),
    _: User = Depends(get_current_operator),
) -> CommonStatusOptionListResponse:
    """Endpoint reutilizável para listar status (public_id e name)."""
    statuses = common_service.get_statuses_options(entity=entity)
    return APIResponse(
        success=True,
        message="Status recuperados com sucesso.",
        data=statuses,
    )


@router.get(
    "/users",
    response_model=CommonUserOptionListResponse,
    status_code=status.HTTP_200_OK,
)
def get_common_users(
    search: Optional[str] = Query(
        None, description="Busca por nome, matrícula, CPF, setor ou cargo"
    ),
    user_type: Optional[str] = Query(
        None, description="Filtra por requester ou system_user"
    ),
    common_service: CommonService = Depends(get_common_service),
    _: User = Depends(get_current_operator),
) -> CommonUserOptionListResponse:
    """Endpoint reutilizável para listar usuários/colaboradores."""
    data = common_service.list_users_options(search=search, user_type=user_type)
    return APIResponse(
        success=True,
        message="Usuários listados com sucesso.",
        data=data,
    )


@router.get(
    "/jobs",
    response_model=CommonJobOptionListResponse,
    status_code=status.HTTP_200_OK,
)
def get_common_jobs(
    search: Optional[str] = Query(
        None, description="Busca opcional por nome do cargo"
    ),
    common_service: CommonService = Depends(get_common_service),
    _: User = Depends(get_current_operator),
) -> CommonJobOptionListResponse:
    """Endpoint reutilizável para listar cargos (public_id e name)."""
    jobs = common_service.get_jobs_options(search=search)
    return APIResponse(
        success=True,
        message="Cargos recuperados com sucesso.",
        data=jobs,
    )