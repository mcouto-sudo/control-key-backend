from typing import Dict, List, Optional, Tuple
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.status import Status
from app.models.location import Block, BlockFloor, Department, Floor
from app.models.key import Key
from app.models.user import Job, Requester, User


ENTITY_ALIASES: Dict[str, List[str]] = {
    "KEY": ["KEY", "KEYS", "TB_KEY", "TB_KEYS"],
    "USER": ["USER", "USERS", "TB_USER", "TB_USERS"],
    "MOVEMENT": [
        "MOVEMENT",
        "MOVEMENTS",
        "KEY_MOVEMENT",
        "KEY_MOVEMENTS",
        "TB_KEY_MOVEMENT",
        "TB_KEY_MOVEMENTS",
    ],
    "BLOCK": ["BLOCK", "BLOCKS", "TB_BLOCK", "TB_BLOCKS"],
    "FLOOR": ["FLOOR", "FLOORS", "TB_FLOOR", "TB_FLOORS"],
    "DEPARTMENT": [
        "DEPARTMENT",
        "DEPARTMENTS",
        "TB_DEPARTMENT",
        "TB_DEPARTMENTS",
    ],
}


class CommonRepository:
    """Repositório centralizado de acesso a dados para lookups de chaves, blocos, andares, status, usuários e cargos."""

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _floor_order_expressions():
        is_terreo = func.lower(func.coalesce(Floor.name, "")).in_(
            ["terreo", "térreo"]
        )
        terreo_rank = case((is_terreo, 0), else_=1)
        return (terreo_rank.asc(), Floor.name.asc())

    @staticmethod
    def _resolve_entity_variants(entity: str) -> List[str]:
        normalized = entity.strip().upper()
        for aliases in ENTITY_ALIASES.values():
            if normalized in aliases:
                return aliases
        return [normalized]

    def get_all_blocks(self) -> List[Block]:
        """Consulta todos os blocos ordenados por nome."""
        stmt = select(Block).order_by(Block.name.asc())
        result = self.db.execute(stmt)
        return list(result.scalars().all())

    def get_all_floors(self, block_public_id: Optional[str] = None) -> List[Floor]:
        """Consulta andares priorizando o Térreo, filtrando pela relação N:N tb_block_floors quando block_public_id é informado."""
        stmt = select(Floor)

        if block_public_id and block_public_id.strip():
            block = self.db.execute(
                select(Block).where(Block.public_id == block_public_id.strip())
            ).scalar_one_or_none()

            if not block or not block.has_floors:
                return []

            stmt = (
                stmt.join(BlockFloor, BlockFloor.floor_id == Floor.id)
                .where(BlockFloor.block_id == block.id)
                .distinct()
            )

        stmt = stmt.order_by(*self._floor_order_expressions())
        result = self.db.execute(stmt)
        return list(result.scalars().all())

    def get_all_keys_common(
        self,
    ) -> List[
        Tuple[
            Key,
            Optional[str],
            Optional[str],
            Optional[bool],
            Optional[str],
            Optional[str],
        ]
    ]:
        """Consulta chaves ativas/não deletadas para lookup/common retornando chave, bloco e andar."""
        stmt = (
            select(
                Key,
                Block.name.label("block_name"),
                Block.public_id.label("block_public_id"),
                Block.has_floors.label("block_has_floors"),
                Floor.name.label("floor_name"),
                Floor.public_id.label("floor_public_id"),
            )
            .outerjoin(Status, Key.status_id == Status.id)
            .outerjoin(Block, Key.block_id == Block.id)
            .outerjoin(Floor, Key.floor_id == Floor.id)
            .where(
                or_(
                    Status.code.is_(None),
                    func.upper(Status.code) != "DELETE",
                )
            )
            .order_by(Key.identifier_code.asc())
        )
        result = self.db.execute(stmt)
        return list(result.all())

    def get_all_statuses_options(
        self,
        entity: Optional[str] = None,
        include_deleted: bool = True,
    ) -> List[Status]:
        """Consulta status ordenados por nome, incluindo 'DELETE' por padrão e com filtro flexível por entidade."""
        stmt = select(Status)

        if not include_deleted:
            stmt = stmt.where(
                func.upper(func.coalesce(Status.code, "")) != "DELETE"
            )

        if entity and entity.strip():
            variants = self._resolve_entity_variants(entity)
            stmt = stmt.where(func.upper(Status.entity).in_(variants))

        stmt = stmt.order_by(Status.name.asc())
        result = self.db.execute(stmt)
        return list(result.scalars().all())

    def get_all_users_common(
        self,
        search: Optional[str] = None,
        user_type: Optional[str] = None,
    ) -> List[User]:
        stmt = (
            select(User)
            .options(
                joinedload(User.status),
                joinedload(User.requester).joinedload(Requester.department),
                joinedload(User.requester).joinedload(Requester.job),
                joinedload(User.system_user),
            )
            .outerjoin(Status, User.status_id == Status.id)
            .outerjoin(Requester, Requester.user_id == User.id)
            .outerjoin(Department, Requester.department_id == Department.id)
            .outerjoin(Job, Requester.job_id == Job.id)
            .where(
                or_(
                    Status.code.is_(None),
                    func.upper(Status.code) != "DELETE",
                )
            )
        )

        if user_type and user_type.strip():
            stmt = stmt.where(User.user_type == user_type.strip())

        if search and search.strip():
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    User.name.ilike(term),
                    User.registration_number.ilike(term),
                    Requester.document_number.ilike(term),
                    Department.name.ilike(term),
                    Job.name.ilike(term),
                )
            )

        stmt = stmt.order_by(User.name.asc())
        result = self.db.execute(stmt).unique()
        return list(result.scalars().all())

    def get_all_jobs_common(
        self,
        search: Optional[str] = None,
    ) -> List[Job]:
        """Consulta cargos ordenados por nome, com filtro opcional de busca."""
        stmt = select(Job)

        if search and search.strip():
            term = f"%{search.strip()}%"
            stmt = stmt.where(Job.name.ilike(term))

        stmt = stmt.order_by(Job.name.asc())
        result = self.db.execute(stmt)
        return list(result.scalars().all())