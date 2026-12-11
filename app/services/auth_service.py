from typing import Any, Optional
from sqlalchemy.orm import Session

from app.models.user import SystemUser, User
from app.repositories.user_repository import UserRepository


def _get_rbac_models():
    """Importa SystemUserRole e Role mantendo compatibilidade caso estejam em módulos diferentes."""
    try:
        from app.models.permission import Role, SystemUserRole
        return SystemUserRole, Role
    except ImportError:
        try:
            from app.models.permission import Role, SystemUserRole
            return SystemUserRole, Role
        except ImportError:
            from app.models.user import Role, SystemUserRole
            return SystemUserRole, Role


class AuthService:
    """Serviço que resolve o usuário via UserRepository e verifica admin em tb_system_user_roles."""

    ADMIN_ROLE_CODES = {"admin", "administrator", "superadmin"}

    def __init__(self, db: Session, user_repository: Optional[UserRepository] = None):
        self.db = db
        self.user_repository = user_repository or UserRepository(db)

    def resolve_db_user(
        self,
        sso_user: dict[str, Any],
        operator: Any = None,
    ) -> Optional[User]:
        sso_dict = sso_user or {}
        login = (
            str(sso_dict.get("sam_account_name") or sso_dict.get("login") or "")
            .strip()
            .lower()
            or None
        )
        numcad = str(sso_dict.get("numcad") or "").strip() or None
        mail = str(sso_dict.get("mail") or "").strip() or None

        if operator is not None and getattr(operator, "public_id", None):
            user = self.user_repository.get_by_public_id(str(operator.public_id))
            if user:
                return user

        if numcad:
            user = self.user_repository.get_by_registration_number(numcad)
            if user:
                return user

        if login or mail:
            user = self.user_repository.get_by_login_or_mail(login=login, mail=mail)
            if user:
                return user

        return operator if isinstance(operator, User) else None

    def _resolve_system_user(self, db_user: Optional[User], operator: Any = None) -> Optional[SystemUser]:
        if db_user is not None:
            sys_user = getattr(db_user, "system_user", None)
            if isinstance(sys_user, SystemUser):
                return sys_user
            if getattr(db_user, "id", None) is not None:
                found = (
                    self.db.query(SystemUser)
                    .filter(SystemUser.user_id == db_user.id)
                    .first()
                )
                if found:
                    return found

        if operator is not None:
            op_sys_user = getattr(operator, "system_user", None)
            if isinstance(op_sys_user, SystemUser):
                return op_sys_user
            if getattr(operator, "id", None) is not None:
                found = (
                    self.db.query(SystemUser)
                    .filter(SystemUser.user_id == operator.id)
                    .first()
                )
                if found:
                    return found

        return None

    @classmethod
    def _is_admin_role_code(cls, code: Any) -> bool:
        return str(code or "").strip().lower() in cls.ADMIN_ROLE_CODES

    def get_user_role_codes_from_db(
        self,
        sso_user: dict[str, Any],
        operator: Any = None,
    ) -> list[str]:
        """Busca os códigos de perfis (roles) atribuídos ao operador na tabela tb_system_user_roles."""
        db_user = self.resolve_db_user(sso_user=sso_user or {}, operator=operator)
        system_user = self._resolve_system_user(db_user=db_user, operator=operator)
        if not system_user or getattr(system_user, "id", None) is None:
            return []

        SystemUserRole, Role = _get_rbac_models()

        rows = (
            self.db.query(Role.code)
            .join(SystemUserRole, SystemUserRole.role_id == Role.id)
            .filter(SystemUserRole.system_user_id == system_user.id)
            .all()
        )

        codes: list[str] = []
        for (code,) in rows:
            normalized = str(code or "").strip().lower()
            if normalized and normalized not in codes:
                codes.append(normalized)
        return codes

    def is_user_admin(
        self,
        sso_user: dict[str, Any],
        operator: Any = None,
    ) -> bool:
        """Verifica se o usuário possui algum perfil administrativo em tb_system_user_roles."""
        role_codes = self.get_user_role_codes_from_db(
            sso_user=sso_user or {},
            operator=operator,
        )
        return any(self._is_admin_role_code(code) for code in role_codes)