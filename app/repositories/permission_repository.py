from typing import Dict, List, Optional, Tuple, Union
from sqlalchemy import asc, desc, func, or_
from sqlalchemy.orm import Session, joinedload, load_only

from app.models.permission import (
    Permission,
    Role,
    RolePermission,
    SystemUserPermission,
    SystemUserRole,
)
from app.models.status import Status
from app.models.user import (
    SystemUser,
    User,
)
from app.schemas.permission_schema import (
    RolesFilterParams,
    SystemUserAccessFilterParams,
)


class PermissionRepository:
    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _not_deleted_role_filter():
        return ~Role.status.has(func.upper(func.coalesce(Status.code, "")) == "DELETE")

    @staticmethod
    def _not_deleted_user_filter():
        return ~User.status.has(func.upper(func.coalesce(Status.code, "")) == "DELETE")

    @staticmethod
    def _to_single_value(value: Optional[Union[str, List[str]]]) -> Optional[str]:
        if value is None:
            return None
        if isinstance(value, list):
            for item in value:
                cleaned = str(item).strip()
                if cleaned and cleaned.upper() != "ALL":
                    return cleaned
            return None
        for part in str(value).split(","):
            cleaned = part.strip()
            if cleaned and cleaned.upper() != "ALL":
                return cleaned
        return None

    def _base_role_query(self):
        return (
            self.db.query(Role)
            .filter(self._not_deleted_role_filter())
            .options(
                joinedload(Role.status),
                joinedload(Role.role_permissions).joinedload(RolePermission.permission),
                joinedload(Role.role_screens),
                joinedload(Role.user_roles),
            )
        )

    def _table_role_query(self):
        """Query otimizada para a tabela paginada de perfis."""
        return self.db.query(Role).options(
            load_only(
                Role.id,
                Role.public_id,
                Role.code,
                Role.name,
                Role.description,
                Role.is_system,
                Role.status_id,
                Role.created_at,
            ),
            joinedload(Role.status).load_only(
                Status.id, Status.public_id, Status.code, Status.name, Status.color
            ),
            joinedload(Role.role_permissions)
            .load_only(RolePermission.id, RolePermission.role_id, RolePermission.permission_id)
            .joinedload(RolePermission.permission)
            .load_only(Permission.id, Permission.code, Permission.module),
            joinedload(Role.user_roles).load_only(
                SystemUserRole.id, SystemUserRole.role_id, SystemUserRole.system_user_id
            ),
        )

    # ==========================================
    # Catálogo de Permissões (tb_permissions)
    # ==========================================

    def list_all_permissions(self) -> List[Permission]:
        return (
            self.db.query(Permission)
            .order_by(Permission.id.asc())
            .all()
        )

    def get_permissions_by_codes(self, codes: List[str]) -> List[Permission]:
        if not codes:
            return []
        cleaned = [c.strip() for c in codes if c and c.strip()]
        if not cleaned:
            return []
        return (
            self.db.query(Permission)
            .filter(Permission.code.in_(cleaned))
            .all()
        )

    # ==========================================
    # Perfis de Acesso (tb_roles)
    # ==========================================

    def get_role_by_code(
        self, code: str, include_deleted: bool = False
    ) -> Optional[Role]:
        normalized = code.strip().upper()
        query = (
            self.db.query(Role)
            .options(joinedload(Role.status))
            .filter(func.upper(Role.code) == normalized)
        )
        if not include_deleted:
            query = query.filter(self._not_deleted_role_filter())
        return query.first()

    def get_role_by_name(
        self, name: str, include_deleted: bool = False
    ) -> Optional[Role]:
        normalized = name.strip().lower()
        query = (
            self.db.query(Role)
            .options(joinedload(Role.status))
            .filter(func.lower(Role.name) == normalized)
        )
        if not include_deleted:
            query = query.filter(self._not_deleted_role_filter())
        return query.first()

    def get_role_by_public_id(self, public_id: str) -> Optional[Role]:
        return (
            self._base_role_query()
            .filter(Role.public_id == public_id.strip())
            .first()
        )

    def get_role_only_by_public_id(self, public_id: str) -> Optional[Role]:
        """Carrega apenas os dados do formulário de edição de perfil."""
        return (
            self.db.query(Role)
            .options(
                load_only(
                    Role.id,
                    Role.public_id,
                    Role.code,
                    Role.name,
                    Role.description,
                    Role.is_system,
                    Role.status_id,
                ),
                joinedload(Role.status).load_only(Status.id, Status.public_id),
                joinedload(Role.role_permissions)
                .load_only(RolePermission.id, RolePermission.role_id, RolePermission.permission_id)
                .joinedload(RolePermission.permission)
                .load_only(Permission.id, Permission.code),
            )
            .filter(Role.public_id == public_id.strip(), self._not_deleted_role_filter())
            .first()
        )

    def get_role_status_by_public_id_or_code(self, value: str) -> Optional[Status]:
        cleaned = value.strip()
        return (
            self.db.query(Status)
            .filter(
                Status.entity == "tb_roles",
                or_(
                    Status.public_id == cleaned,
                    func.upper(func.coalesce(Status.code, "")) == cleaned.upper(),
                ),
            )
            .first()
        )

    def get_status_by_public_id_or_code(
        self, value: str, entity: Optional[str] = None
    ) -> Optional[Status]:
        cleaned = (value or "").strip()
        if not cleaned:
            return None

        query = self.db.query(Status).filter(
            or_(
                Status.public_id == cleaned,
                func.upper(func.coalesce(Status.code, "")) == cleaned.upper(),
            )
        )
        if entity:
            query = query.filter(Status.entity == entity)
        return query.first()

    def _build_role_order_clauses(
        self,
        sort_by_raw: Optional[str],
        sort_order_raw: Optional[str],
        joins: dict,
    ):
        field = (sort_by_raw or "name").split(",")[0].strip() or "name"
        order_str = (sort_order_raw or "asc").split(",")[0].strip().lower()
        direction_fn = desc if order_str == "desc" else asc

        direct_sort_map = {
            "id": Role.id,
            "code": Role.code,
            "name": Role.name,
            "is_system": Role.is_system,
            "created_at": Role.created_at,
            "updated_at": Role.updated_at,
        }

        clauses = []
        if field in ("status_name", "status"):
            joins["need_status"] = True
            clauses.append(direction_fn(Status.name))
        elif field in direct_sort_map:
            clauses.append(direction_fn(direct_sort_map[field]))
        else:
            clauses.append(direction_fn(Role.name))

        if field != "id":
            clauses.append(Role.id.asc())

        return clauses

    def search_roles_paginated(
        self, params: RolesFilterParams
    ) -> Tuple[List[Role], int]:
        query = self._table_role_query()
        joined_status = False

        search_val = self._to_single_value(params.search)
        if search_val:
            term = f"%{search_val}%"
            query = query.filter(
                or_(
                    Role.name.ilike(term),
                    Role.code.ilike(term),
                    Role.description.ilike(term),
                )
            )

        code_val = self._to_single_value(params.code)
        if code_val:
            query = query.filter(func.upper(Role.code) == code_val.upper())

        if params.is_system is not None:
            query = query.filter(Role.is_system.is_(params.is_system))

        if params.module:
            module_val = params.module.strip().lower()
            query = query.filter(
                Role.role_permissions.any(
                    RolePermission.permission.has(
                        func.lower(Permission.module) == module_val
                    )
                )
            )

        status_val = self._to_single_value(params.status_public_id)
        if status_val:
            query = query.join(Role.status).filter(
                or_(
                    Status.public_id == status_val,
                    func.lower(Status.code) == status_val.lower(),
                    func.lower(Status.name) == status_val.lower(),
                )
            )
            joined_status = True
        else:
            query = query.filter(self._not_deleted_role_filter())

        total_items = query.distinct().count()

        joins = {"need_status": False}
        order_clauses = self._build_role_order_clauses(
            params.sort_by, params.sort_order, joins
        )

        if joins["need_status"] and not joined_status:
            query = query.outerjoin(Role.status)

        query = query.order_by(*order_clauses)

        if not params.all:
            offset = (params.page - 1) * params.page_size
            query = query.offset(offset).limit(params.page_size)

        items = query.all()
        return items, total_items

    # ==========================================
    # Acessos por Usuário do Sistema
    # ==========================================

    def _base_system_user_query(self):
        return (
            self.db.query(SystemUser)
            .join(SystemUser.user)
            .filter(self._not_deleted_user_filter())
            .options(
                joinedload(SystemUser.user),
                joinedload(SystemUser.user_roles)
                .joinedload(SystemUserRole.role)
                .joinedload(Role.role_permissions)
                .joinedload(RolePermission.permission),
                joinedload(SystemUser.user_permissions).joinedload(
                    SystemUserPermission.permission
                ),
            )
        )

    def get_system_user_by_user_public_id(
        self, user_public_id: str
    ) -> Optional[SystemUser]:
        return (
            self._base_system_user_query()
            .filter(User.public_id == user_public_id.strip())
            .first()
        )

    def search_user_accesses_paginated(
        self, params: SystemUserAccessFilterParams
    ) -> Tuple[List[SystemUser], int]:
        query = self._base_system_user_query()

        search_val = self._to_single_value(params.search)
        if search_val:
            term = f"%{search_val}%"
            query = query.filter(
                or_(
                    User.name.ilike(term),
                    SystemUser.email.ilike(term),
                    User.registration_number.ilike(term),
                )
            )

        role_val = self._to_single_value(params.role_public_id)
        if role_val:
            query = query.filter(
                SystemUser.user_roles.any(
                    SystemUserRole.role.has(Role.public_id == role_val)
                )
            )

        if params.has_overrides is True:
            query = query.filter(SystemUser.user_permissions.any())
        elif params.has_overrides is False:
            query = query.filter(~SystemUser.user_permissions.any())

        total_items = query.distinct().count()

        sort_field = (params.sort_by or "name").strip()
        direction_fn = (
            desc if (params.sort_order or "asc").strip().lower() == "desc" else asc
        )

        if sort_field == "email":
            query = query.order_by(direction_fn(SystemUser.email), SystemUser.id.asc())
        elif sort_field == "created_at":
            query = query.order_by(direction_fn(SystemUser.created_at), SystemUser.id.asc())
        else:
            query = query.order_by(direction_fn(User.name), SystemUser.id.asc())

        if not params.all:
            offset = (params.page - 1) * params.page_size
            query = query.offset(offset).limit(params.page_size)

        items = query.all()
        return items, total_items

    # ==========================================
    # KPIs / Estatísticas
    # ==========================================

    def get_stats(self) -> Dict[str, int]:
        total_roles = (
            self.db.query(func.count(Role.id))
            .filter(self._not_deleted_role_filter())
            .scalar()
            or 0
        )

        active_roles = (
            self.db.query(func.count(Role.id))
            .join(Role.status)
            .filter(func.upper(func.coalesce(Status.code, "")) == "ACTIVE")
            .scalar()
            or 0
        )

        total_permissions = self.db.query(func.count(Permission.id)).scalar() or 0

        total_assigned_users = (
            self.db.query(func.count(func.distinct(SystemUserRole.system_user_id)))
            .join(SystemUserRole.role)
            .join(SystemUserRole.system_user)
            .join(SystemUser.user)
            .filter(
                self._not_deleted_role_filter(),
                self._not_deleted_user_filter(),
            )
            .scalar()
            or 0
        )

        return {
            "total_roles": int(total_roles),
            "active_roles": int(active_roles),
            "total_permissions": int(total_permissions),
            "total_assigned_users": int(total_assigned_users),
        }

    # ==========================================
    # Controle de Sessão / Transação
    # ==========================================

    def add(self, instance) -> None:
        self.db.add(instance)

    def delete(self, instance) -> None:
        self.db.delete(instance)

    def flush(self) -> None:
        self.db.flush()

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()