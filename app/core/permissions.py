from typing import Set
from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.sso import get_current_operator
from app.models.permission import (
    Permission,
    Role,
    RolePermission,
    SystemUserPermission,
    SystemUserRole,
)
from app.models.user import SystemUser, User

ADMIN_ROLE_CODES = {"admin", "administrator", "superadmin"}


def _resolve_system_user(db: Session, operator: User) -> SystemUser | None:
    sys_user = getattr(operator, "system_user", None)
    if isinstance(sys_user, SystemUser):
        return sys_user
    if getattr(operator, "id", None) is not None:
        return (
            db.query(SystemUser)
            .filter(SystemUser.user_id == operator.id)
            .first()
        )
    return None


def get_operator_effective_permissions(db: Session, operator: User) -> Set[str]:
    """Calcula as permissões efetivas do operador via tb_system_user_roles + exceções ALLOW/DENY."""
    sys_user = _resolve_system_user(db, operator)
    if not sys_user or getattr(sys_user, "id", None) is None:
        return set()

    role_rows = (
        db.query(Role.id, Role.code)
        .join(SystemUserRole, SystemUserRole.role_id == Role.id)
        .filter(SystemUserRole.system_user_id == sys_user.id)
        .all()
    )

    role_ids: list[int] = []
    role_codes: set[str] = set()
    for role_id, code in role_rows:
        if role_id is not None:
            role_ids.append(role_id)
        normalized_code = str(code or "").strip().lower()
        if normalized_code:
            role_codes.add(normalized_code)

    if role_codes.intersection(ADMIN_ROLE_CODES):
        all_perms = db.query(Permission.code).all()
        return {str(code).strip() for (code,) in all_perms if code}

    effective: Set[str] = set()
    if role_ids:
        role_perms = (
            db.query(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .filter(RolePermission.role_id.in_(role_ids))
            .all()
        )
        effective.update(str(code).strip() for (code,) in role_perms if code)

    overrides = (
        db.query(Permission.code, SystemUserPermission.effect)
        .join(Permission, Permission.id == SystemUserPermission.permission_id)
        .filter(SystemUserPermission.system_user_id == sys_user.id)
        .all()
    )
    for code, effect in overrides:
        perm_code = str(code or "").strip()
        if not perm_code:
            continue
        effect_upper = str(effect or "").strip().upper()
        if effect_upper == "ALLOW":
            effective.add(perm_code)
        elif effect_upper == "DENY":
            effective.discard(perm_code)

    return effective


def require_permission(permission_code: str):
    """Dependência FastAPI que exige uma permissão específica do operador autenticado."""

    def dependency(
        operator: User = Depends(get_current_operator),
        db: Session = Depends(get_db),
    ) -> User:
        effective = get_operator_effective_permissions(db, operator)
        if permission_code not in effective:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Acesso negado. Permissão necessária: '{permission_code}'.",
            )
        return operator

    return dependency


def require_any_permission(*permission_codes: str):
    """Exige que o operador possua ao menos uma das permissões informadas."""

    def dependency(
        operator: User = Depends(get_current_operator),
        db: Session = Depends(get_db),
    ) -> User:
        effective = get_operator_effective_permissions(db, operator)
        if not any(code in effective for code in permission_codes):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Acesso negado. Requer uma das permissões: {', '.join(permission_codes)}.",
            )
        return operator

    return dependency