from typing import List, Optional, Sequence, Set, Tuple
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload
from app.models.status import Status
from app.models.permission import (
    Permission,
    Role,
    RolePermission,
    RoleScreen,
    Screen,
    SystemUserPermission,
    SystemUserRole,
    SystemUserScreen,
)
from app.models.user import SystemUser, User

ADMIN_ROLE_CODES = {"ADMIN", "ADMINISTRATOR", "SUPERADMIN"}


class ScreenRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_all(self, include_inactive: bool = False) -> List[Screen]:
        query = (
            self.db.query(Screen)
            .join(Status, Screen.status_id == Status.id)
            .options(
                joinedload(Screen.status),
                joinedload(Screen.permission),
                joinedload(Screen.parent),
            )
            .order_by(Screen.module.asc(), Screen.sort_order.asc(), Screen.id.asc())
        )
        if not include_inactive:
            query = query.filter(Status.code == "ACTIVE")
        return query.all()

    def get_by_public_id(self, public_id: str) -> Optional[Screen]:
        return (
            self.db.query(Screen)
            .options(
                joinedload(Screen.status),
                joinedload(Screen.permission),
                joinedload(Screen.parent),
            )
            .filter(Screen.public_id == public_id)
            .first()
        )

    def get_by_code(self, code: str) -> Optional[Screen]:
        return self.db.query(Screen).filter(Screen.code == code).first()

    def get_by_route(self, route: str) -> Optional[Screen]:
        return self.db.query(Screen).filter(Screen.route == route).first()

    def get_by_codes(self, codes: Sequence[str]) -> List[Screen]:
        if not codes:
            return []
        return self.db.query(Screen).filter(Screen.code.in_(codes)).all()

    def get_permission_by_code(self, code: str) -> Optional[Permission]:
        return self.db.query(Permission).filter(Permission.code == code).first()

    def get_role_by_public_id(self, role_public_id: str) -> Optional[Role]:
        return self.db.query(Role).filter(Role.public_id == role_public_id).first()

    def get_system_user_by_user_public_id(
        self, user_public_id: str
    ) -> Optional[SystemUser]:
        return (
            self.db.query(SystemUser)
            .join(User, SystemUser.user_id == User.id)
            .filter(User.public_id == user_public_id)
            .first()
        )

    def get_system_user_by_user_id(self, user_id: int) -> Optional[SystemUser]:
        return (
            self.db.query(SystemUser)
            .filter(SystemUser.user_id == user_id)
            .first()
        )

    def create(self, screen: Screen) -> Screen:
        self.db.add(screen)
        self.db.flush()
        return screen

    # ------------------------------------------------------------------------
    # Consultas e Sincronização de Perfis x Telas
    # ------------------------------------------------------------------------
    def get_role_screen_codes(self, role_id: int) -> List[str]:
        rows = (
            self.db.query(Screen.code)
            .join(RoleScreen, RoleScreen.screen_id == Screen.id)
            .filter(RoleScreen.role_id == role_id)
            .order_by(Screen.sort_order.asc(), Screen.id.asc())
            .all()
        )
        return [row[0] for row in rows]

    def replace_role_screens(self, role_id: int, screen_ids: List[int]) -> None:
        self.db.query(RoleScreen).filter(RoleScreen.role_id == role_id).delete()
        for screen_id in screen_ids:
            self.db.add(RoleScreen(role_id=role_id, screen_id=screen_id))

    # ------------------------------------------------------------------------
    # Consultas e Sincronização de Operadores x Telas / Permissões
    # ------------------------------------------------------------------------
    def get_user_role_ids(self, system_user_id: int) -> List[int]:
        rows = (
            self.db.query(SystemUserRole.role_id)
            .filter(SystemUserRole.system_user_id == system_user_id)
            .all()
        )
        return [row[0] for row in rows]

    def is_system_user_admin(self, system_user_id: int) -> bool:
        role_rows = (
            self.db.query(func.upper(func.coalesce(Role.code, "")))
            .join(SystemUserRole, SystemUserRole.role_id == Role.id)
            .filter(SystemUserRole.system_user_id == system_user_id)
            .all()
        )
        return any(str(code or "").strip() in ADMIN_ROLE_CODES for (code,) in role_rows)

    def get_screen_codes_for_roles(self, role_ids: List[int]) -> Set[str]:
        if not role_ids:
            return set()
        rows = (
            self.db.query(Screen.code)
            .join(RoleScreen, RoleScreen.screen_id == Screen.id)
            .filter(RoleScreen.role_id.in_(role_ids))
            .all()
        )
        return {row[0] for row in rows}

    def get_user_screen_overrides(
        self, system_user_id: int
    ) -> List[Tuple[str, str]]:
        rows = (
            self.db.query(Screen.code, SystemUserScreen.effect)
            .join(SystemUserScreen, SystemUserScreen.screen_id == Screen.id)
            .filter(SystemUserScreen.system_user_id == system_user_id)
            .all()
        )
        return [(row[0], row[1]) for row in rows]

    def replace_user_screen_overrides(
        self,
        system_user_id: int,
        allow_screen_ids: List[int],
        deny_screen_ids: List[int],
        assigned_by_user_id: Optional[int],
    ) -> None:
        self.db.query(SystemUserScreen).filter(
            SystemUserScreen.system_user_id == system_user_id
        ).delete()

        for screen_id in allow_screen_ids:
            self.db.add(
                SystemUserScreen(
                    system_user_id=system_user_id,
                    screen_id=screen_id,
                    effect="ALLOW",
                    assigned_by=assigned_by_user_id,
                )
            )

        for screen_id in deny_screen_ids:
            self.db.add(
                SystemUserScreen(
                    system_user_id=system_user_id,
                    screen_id=screen_id,
                    effect="DENY",
                    assigned_by=assigned_by_user_id,
                )
            )

    def get_user_effective_permission_codes(
        self, system_user: SystemUser
    ) -> Set[str]:
        if self.is_system_user_admin(system_user.id):
            return {row[0] for row in self.db.query(Permission.code).all() if row[0]}

        role_ids = self.get_user_role_ids(system_user.id)
        effective: Set[str] = set()

        if role_ids:
            role_perms = (
                self.db.query(Permission.code)
                .join(
                    RolePermission,
                    RolePermission.permission_id == Permission.id,
                )
                .filter(RolePermission.role_id.in_(role_ids))
                .all()
            )
            effective.update(row[0] for row in role_perms if row[0])

        overrides = (
            self.db.query(Permission.code, SystemUserPermission.effect)
            .join(
                SystemUserPermission,
                SystemUserPermission.permission_id == Permission.id,
            )
            .filter(SystemUserPermission.system_user_id == system_user.id)
            .all()
        )
        for code, effect in overrides:
            if not code:
                continue
            if effect == "ALLOW":
                effective.add(code)
            elif effect == "DENY":
                effective.discard(code)

        return effective