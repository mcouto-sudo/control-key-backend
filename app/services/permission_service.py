import math
import re
from typing import Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.permission import (
    Permission,
    Role,
    RolePermission,
    RoleScreen,
    Screen,
    SystemUserPermission,
    SystemUserRole,
)
from app.models.status import Status
from app.models.user import (
    SystemUser,
    User,
)
from app.repositories.audit_log_repository import AuditLogRepository
from app.repositories.permission_repository import PermissionRepository
from app.repositories.status_repository import StatusRepository
from app.schemas.base_schema import PaginationMeta
from app.schemas.permission_schema import (
    PermissionItemResponse,
    PermissionModuleGroupResponse,
    RoleCreatePayload,
    RoleItemResponse,
    RoleOnlyData,
    RoleScreenAssignmentItem,
    RoleScreenLinkResponse,
    RolesFilterParams,
    RolesPaginatedData,
    RoleTableItemResponse,
    RoleUpdatePayload,
    SystemUserAccessDetailResponse,
    SystemUserAccessFilterParams,
    SystemUserAccessPaginatedData,
    SystemUserAccessTableItemResponse,
    SystemUserAccessUpdatePayload,
    UserPermissionOverrideItem,
)

MODULE_LABELS: Dict[str, str] = {
    "movements": "Movimentações",
    "keys": "Controle de Chaves",
    "collaborators": "Colaboradores",
    "permissions": "Permissões e Acessos",
}


class PermissionService:
    def __init__(self, db: Session):
        self.db = db
        self.perm_repo = PermissionRepository(db)
        self.status_repo = StatusRepository(db)
        self.audit_repo = AuditLogRepository(db)

    @staticmethod
    def _normalize_role_code(raw_code: str) -> str:
        cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", raw_code.strip()).strip("_").upper()
        if not cleaned:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Código do perfil inválido.",
            )
        return cleaned

    @staticmethod
    def _serialize_permission(permission: Permission) -> PermissionItemResponse:
        return PermissionItemResponse(
            public_id=permission.public_id,
            code=permission.code,
            name=permission.name,
            module=permission.module,
            description=getattr(permission, "description", None),
            created_at=getattr(permission, "created_at", None),
        )

    def _serialize_role_table_item(self, role: Role) -> RoleTableItemResponse:
        status_obj: Optional[Status] = getattr(role, "status", None)
        role_perms = getattr(role, "role_permissions", None) or []
        perm_codes = sorted(
            [
                rp.permission.code
                for rp in role_perms
                if getattr(rp, "permission", None) is not None
            ]
        )
        user_roles = getattr(role, "user_roles", None) or []

        return RoleTableItemResponse(
            public_id=role.public_id,
            code=role.code,
            name=role.name,
            description=getattr(role, "description", None),
            is_system=bool(getattr(role, "is_system", False)),
            status_public_id=status_obj.public_id if status_obj else None,
            status_code=getattr(status_obj, "code", None) if status_obj else None,
            status_name=status_obj.name if status_obj else None,
            status_color=getattr(status_obj, "color", None) if status_obj else None,
            permissions_count=len(perm_codes),
            users_count=len(user_roles),
            permission_codes=perm_codes,
            created_at=getattr(role, "created_at", None),
        )

    def _serialize_role(self, role: Role) -> RoleItemResponse:
        status_obj: Optional[Status] = getattr(role, "status", None)
        role_perms = getattr(role, "role_permissions", None) or []
        permissions = [
            self._serialize_permission(rp.permission)
            for rp in role_perms
            if getattr(rp, "permission", None) is not None
        ]
        permissions.sort(key=lambda p: p.code)
        user_roles = getattr(role, "user_roles", None) or []

        return RoleItemResponse(
            public_id=role.public_id,
            code=role.code,
            name=role.name,
            description=getattr(role, "description", None),
            is_system=bool(getattr(role, "is_system", False)),
            status_public_id=status_obj.public_id if status_obj else None,
            status_code=getattr(status_obj, "code", None) if status_obj else None,
            status_name=status_obj.name if status_obj else None,
            status_color=getattr(status_obj, "color", None) if status_obj else None,
            users_count=len(user_roles),
            permissions=permissions,
            permission_codes=[p.code for p in permissions],
            created_at=getattr(role, "created_at", None),
            updated_at=getattr(role, "updated_at", None),
        )

    def _resolve_permissions_by_codes(self, codes: List[str]) -> List[Permission]:
        unique_codes = list(
            dict.fromkeys(c.strip() for c in codes if c and c.strip())
        )
        if not unique_codes:
            return []

        found = self.perm_repo.get_permissions_by_codes(unique_codes)
        found_map = {p.code: p for p in found}
        missing = [c for c in unique_codes if c not in found_map]
        if missing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Permissão(ões) não encontrada(s): {', '.join(missing)}.",
            )

        return [found_map[c] for c in unique_codes]

    def _resolve_role_status(self, status_public_id: Optional[str]) -> Status:
        if status_public_id:
            st = self.perm_repo.get_role_status_by_public_id_or_code(status_public_id)
            if not st:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Status do perfil não encontrado.",
                )
            return st

        default_status = self.status_repo.get_by_code_and_entity(
            "ACTIVE", "tb_roles"
        )
        if not default_status:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Status 'ACTIVE' não configurado para tb_roles.",
            )
        return default_status

    def _resolve_role_screen_status(
        self,
        status_public_id: Optional[str] = None,
        status_code: Optional[str] = None,
        required: bool = False,
    ) -> Optional[Status]:
        lookup = (status_public_id or status_code or "").strip()
        if lookup:
            st = self.perm_repo.get_status_by_public_id_or_code(
                lookup, entity="tb_role_screens"
            ) or self.perm_repo.get_status_by_public_id_or_code(lookup)
            if not st:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Status '{lookup}' não encontrado para vínculo de tela.",
                )
            return st

        if not required:
            return None

        default_status = (
            self.status_repo.get_by_code_and_entity("ACTIVE", "tb_role_screens")
            or self.perm_repo.get_status_by_public_id_or_code("ACTIVE")
        )
        if not default_status:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Status 'ACTIVE' não configurado para vínculo de telas.",
            )
        return default_status

    @staticmethod
    def _extract_user_access_data(sys_user: SystemUser) -> dict:
        user_roles = getattr(sys_user, "user_roles", None) or []
        primary_role: Optional[Role] = (
            user_roles[0].role if user_roles and user_roles[0].role else None
        )

        role_perm_codes: List[str] = []
        if primary_role:
            role_perms = getattr(primary_role, "role_permissions", None) or []
            role_perm_codes = sorted(
                [
                    rp.permission.code
                    for rp in role_perms
                    if getattr(rp, "permission", None) is not None
                ]
            )

        user_overrides = getattr(sys_user, "user_permissions", None) or []
        allow_codes: List[str] = []
        deny_codes: List[str] = []
        override_items: List[UserPermissionOverrideItem] = []

        for item in user_overrides:
            perm = getattr(item, "permission", None)
            if not perm:
                continue
            effect = (item.effect or "").strip().upper()
            if effect == "ALLOW":
                allow_codes.append(perm.code)
            elif effect == "DENY":
                deny_codes.append(perm.code)

            override_items.append(
                UserPermissionOverrideItem(
                    permission_code=perm.code,
                    permission_name=perm.name,
                    effect="ALLOW" if effect == "ALLOW" else "DENY",
                )
            )

        effective_set = set(role_perm_codes)
        effective_set.update(allow_codes)
        effective_set.difference_update(deny_codes)

        return {
            "role": primary_role,
            "role_permission_codes": role_perm_codes,
            "allow_permissions": sorted(allow_codes),
            "deny_permissions": sorted(deny_codes),
            "overrides": sorted(override_items, key=lambda o: o.permission_code),
            "effective_permissions": sorted(effective_set),
        }

    def _serialize_user_access_table(
        self, sys_user: SystemUser
    ) -> SystemUserAccessTableItemResponse:
        user_obj: User = sys_user.user
        extracted = self._extract_user_access_data(sys_user)
        primary_role: Optional[Role] = extracted["role"]

        return SystemUserAccessTableItemResponse(
            user_public_id=user_obj.public_id,
            name=user_obj.name,
            email=sys_user.email,
            registration_number=getattr(user_obj, "registration_number", None),
            role_public_id=primary_role.public_id if primary_role else None,
            role_code=primary_role.code if primary_role else None,
            role_name=primary_role.name if primary_role else None,
            allow_permissions=extracted["allow_permissions"],
            deny_permissions=extracted["deny_permissions"],
            effective_permissions=extracted["effective_permissions"],
            effective_permissions_count=len(extracted["effective_permissions"]),
        )

    def _serialize_user_access_detail(
        self, sys_user: SystemUser
    ) -> SystemUserAccessDetailResponse:
        user_obj: User = sys_user.user
        extracted = self._extract_user_access_data(sys_user)
        primary_role: Optional[Role] = extracted["role"]

        return SystemUserAccessDetailResponse(
            user_public_id=user_obj.public_id,
            name=user_obj.name,
            email=sys_user.email,
            registration_number=getattr(user_obj, "registration_number", None),
            role_public_id=primary_role.public_id if primary_role else None,
            role_code=primary_role.code if primary_role else None,
            role_name=primary_role.name if primary_role else None,
            role_permission_codes=extracted["role_permission_codes"],
            overrides=extracted["overrides"],
            allow_permissions=extracted["allow_permissions"],
            deny_permissions=extracted["deny_permissions"],
            effective_permissions=extracted["effective_permissions"],
        )

    # ==========================================
    # Estatísticas e Catálogo
    # ==========================================

    def get_permission_stats(self) -> Dict[str, int]:
        return self.perm_repo.get_stats()

    def list_permissions(self) -> List[PermissionItemResponse]:
        items = self.perm_repo.list_all_permissions()
        return [self._serialize_permission(item) for item in items]

    def list_permissions_grouped(self) -> List[PermissionModuleGroupResponse]:
        items = self.perm_repo.list_all_permissions()
        grouped: Dict[str, List[PermissionItemResponse]] = {}

        for item in items:
            grouped.setdefault(item.module, []).append(
                self._serialize_permission(item)
            )

        return [
            PermissionModuleGroupResponse(
                module=module_key,
                module_label=MODULE_LABELS.get(module_key, module_key.capitalize()),
                permissions=perms,
            )
            for module_key, perms in grouped.items()
        ]

    # ==========================================
    # Perfis de Acesso (Roles)
    # ==========================================

    def search_roles_paginated(
        self, params: RolesFilterParams
    ) -> RolesPaginatedData:
        items, total_items = self.perm_repo.search_roles_paginated(params)
        effective_page_size = (
            max(1, total_items) if params.all else max(1, params.page_size)
        )
        total_pages = max(1, math.ceil(total_items / effective_page_size))
        current_page = 1 if params.all else params.page

        return RolesPaginatedData(
            items=[self._serialize_role_table_item(item) for item in items],
            pagination=PaginationMeta(
                page=current_page,
                page_size=effective_page_size,
                total_items=total_items,
                total_pages=total_pages,
                has_next=current_page < total_pages,
                has_previous=current_page > 1,
            ),
        )

    def get_role(self, role_public_id: str) -> RoleItemResponse:
        role = self.perm_repo.get_role_by_public_id(role_public_id)
        if not role:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Perfil de acesso não encontrado.",
            )
        return self._serialize_role(role)

    def get_role_only(self, role_public_id: str) -> RoleOnlyData:
        role = self.perm_repo.get_role_only_by_public_id(role_public_id)
        if not role:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Perfil de acesso não encontrado.",
            )

        status_obj: Optional[Status] = getattr(role, "status", None)
        role_perms = getattr(role, "role_permissions", None) or []
        perm_codes = sorted(
            [
                rp.permission.code
                for rp in role_perms
                if getattr(rp, "permission", None) is not None
            ]
        )

        return RoleOnlyData(
            public_id=role.public_id,
            code=role.code,
            name=role.name,
            description=getattr(role, "description", None),
            is_system=bool(getattr(role, "is_system", False)),
            status_public_id=status_obj.public_id if status_obj else None,
            permission_codes=perm_codes,
        )

    def create_role(
        self,
        payload: RoleCreatePayload,
        operator: Optional[User] = None,
        ip_address: Optional[str] = None,
    ) -> RoleItemResponse:
        normalized_code = self._normalize_role_code(payload.code)
        normalized_name = payload.name.strip()

        existing_code = self.perm_repo.get_role_by_code(
            normalized_code, include_deleted=True
        )
        existing_name = self.perm_repo.get_role_by_name(
            normalized_name, include_deleted=True
        )

        target_status = self._resolve_role_status(payload.status_public_id)
        permissions = self._resolve_permissions_by_codes(payload.permission_codes)

        if existing_code:
            is_deleted = (
                existing_code.status is not None
                and (existing_code.status.code or "").strip().upper() == "DELETE"
            )
            if not is_deleted:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Já existe um perfil cadastrado com o código '{normalized_code}'.",
                )

            if existing_name and existing_name.id != existing_code.id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Já existe um perfil cadastrado com o nome '{normalized_name}'.",
                )

            try:
                existing_code.name = normalized_name
                existing_code.description = (
                    payload.description.strip() if payload.description else None
                )
                existing_code.status_id = target_status.id
                existing_code.role_permissions.clear()
                self.perm_repo.flush()

                for perm in permissions:
                    existing_code.role_permissions.append(
                        RolePermission(role_id=existing_code.id, permission_id=perm.id)
                    )

                if operator:
                    self.audit_repo.create(
                        user_id=operator.id,
                        affected_table="tb_roles",
                        record_id=existing_code.id,
                        action="UPDATE",
                        old_data={"code": existing_code.code, "status": "DELETE"},
                        new_data={
                            "code": existing_code.code,
                            "name": existing_code.name,
                            "permissions": [p.code for p in permissions],
                        },
                        ip_address=ip_address,
                        notes=f"Reativação do perfil {existing_code.code}",
                    )

                self.perm_repo.commit()
            except Exception:
                self.perm_repo.rollback()
                raise

            reactivated = self.perm_repo.get_role_by_public_id(existing_code.public_id)
            if not reactivated:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Falha ao recuperar perfil reativado.",
                )
            return self._serialize_role(reactivated)

        if existing_name:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Já existe um perfil cadastrado com o nome '{normalized_name}'.",
            )

        new_role = Role(
            code=normalized_code,
            name=normalized_name,
            description=payload.description.strip() if payload.description else None,
            is_system=False,
            status_id=target_status.id,
        )

        try:
            self.perm_repo.add(new_role)
            self.perm_repo.flush()

            for perm in permissions:
                self.perm_repo.add(
                    RolePermission(role_id=new_role.id, permission_id=perm.id)
                )

            if operator:
                self.audit_repo.create(
                    user_id=operator.id,
                    affected_table="tb_roles",
                    record_id=new_role.id,
                    action="INSERT",
                    old_data=None,
                    new_data={
                        "code": new_role.code,
                        "name": new_role.name,
                        "permissions": [p.code for p in permissions],
                    },
                    ip_address=ip_address,
                    notes=f"Criação do perfil {new_role.code}",
                )

            self.perm_repo.commit()
        except Exception:
            self.perm_repo.rollback()
            raise

        created = self.perm_repo.get_role_by_public_id(new_role.public_id)
        if not created:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Falha ao recuperar perfil criado.",
            )
        return self._serialize_role(created)

    def update_role(
        self,
        role_public_id: str,
        payload: RoleUpdatePayload,
        operator: Optional[User] = None,
        ip_address: Optional[str] = None,
    ) -> RoleItemResponse:
        role = self.perm_repo.get_role_by_public_id(role_public_id)
        if not role:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Perfil de acesso não encontrado.",
            )

        old_snapshot = {
            "code": role.code,
            "name": role.name,
            "status_id": role.status_id,
            "permissions": [
                rp.permission.code
                for rp in (role.role_permissions or [])
                if rp.permission
            ],
        }

        if payload.code is not None and not role.is_system:
            normalized_code = self._normalize_role_code(payload.code)
            if normalized_code != role.code:
                dup_code = self.perm_repo.get_role_by_code(
                    normalized_code, include_deleted=True
                )
                if dup_code and dup_code.id != role.id:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"Já existe outro perfil com o código '{normalized_code}'.",
                    )
                role.code = normalized_code

        if payload.name is not None:
            normalized_name = payload.name.strip()
            if normalized_name.lower() != role.name.lower():
                dup_name = self.perm_repo.get_role_by_name(
                    normalized_name, include_deleted=True
                )
                if dup_name and dup_name.id != role.id:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"Já existe outro perfil com o nome '{normalized_name}'.",
                    )
                role.name = normalized_name

        target_status: Optional[Status] = None
        if payload.status_public_id is not None:
            if role.is_system:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Não é permitido alterar o status de perfis nativos do sistema.",
                )
            target_status = self._resolve_role_status(payload.status_public_id)

        permissions: Optional[List[Permission]] = None
        if payload.permission_codes is not None:
            permissions = self._resolve_permissions_by_codes(payload.permission_codes)

        try:
            if payload.description is not None:
                role.description = payload.description.strip() or None

            if target_status is not None:
                role.status_id = target_status.id

            if permissions is not None:
                role.role_permissions.clear()
                self.perm_repo.flush()
                for perm in permissions:
                    role.role_permissions.append(
                        RolePermission(role_id=role.id, permission_id=perm.id)
                    )

            if operator:
                self.audit_repo.create(
                    user_id=operator.id,
                    affected_table="tb_roles",
                    record_id=role.id,
                    action="UPDATE",
                    old_data=old_snapshot,
                    new_data={
                        "code": role.code,
                        "name": role.name,
                        "status_id": role.status_id,
                        "permissions": (
                            [p.code for p in permissions]
                            if permissions is not None
                            else old_snapshot["permissions"]
                        ),
                    },
                    ip_address=ip_address,
                    notes=f"Atualização do perfil {role.code}",
                )

            self.perm_repo.commit()
        except Exception:
            self.perm_repo.rollback()
            raise

        updated = self.perm_repo.get_role_by_public_id(role.public_id)
        if not updated:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Falha ao recuperar perfil atualizado.",
            )
        return self._serialize_role(updated)

    def assign_role_screens_by_public_ids(
        self,
        role_public_id: str,
        screen_public_ids: Optional[List[str]] = None,
        items: Optional[List[RoleScreenAssignmentItem]] = None,
        status_public_id: Optional[str] = None,
        status_code: Optional[str] = None,
        replace: bool = False,
        operator: Optional[User] = None,
        ip_address: Optional[str] = None,
    ) -> List[RoleScreenLinkResponse]:
        """
        Adiciona telas ao perfil via screen_public_ids (ou items) e/ou altera
        o status dos vínculos existentes em tb_role_screens.
        """
        role = self.perm_repo.get_role_by_public_id(role_public_id)
        if not role:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Perfil de acesso não encontrado.",
            )

        batch_status = self._resolve_role_screen_status(
            status_public_id=status_public_id,
            status_code=status_code,
            required=False,
        )
        default_new_status = batch_status or self._resolve_role_screen_status(
            required=True
        )

        ordered_entries: List[tuple[str, Optional[Status]]] = []
        seen_ids = set()

        for item in items or []:
            pid = (item.screen_public_id or "").strip()
            if not pid or pid in seen_ids:
                continue
            seen_ids.add(pid)
            item_status = (
                self._resolve_role_screen_status(
                    status_public_id=item.status_public_id,
                    status_code=item.status_code,
                    required=False,
                )
                or batch_status
            )
            ordered_entries.append((pid, item_status))

        for raw_pid in screen_public_ids or []:
            pid = (raw_pid or "").strip()
            if not pid or pid in seen_ids:
                continue
            seen_ids.add(pid)
            ordered_entries.append((pid, batch_status))

        target_pids = [pid for pid, _ in ordered_entries]
        found_screens = (
            self.db.query(Screen).filter(Screen.public_id.in_(target_pids)).all()
            if target_pids
            else []
        )
        screens_by_pid = {s.public_id: s for s in found_screens}
        missing_pids = [pid for pid in target_pids if pid not in screens_by_pid]
        if missing_pids:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Tela(s) não encontrada(s): {', '.join(missing_pids)}.",
            )

        existing_links = (
            self.db.query(RoleScreen).filter(RoleScreen.role_id == role.id).all()
        )
        links_by_screen_id = {link.screen_id: link for link in existing_links}
        target_screen_ids = {screens_by_pid[pid].id for pid in target_pids}

        old_snapshot = [
            {
                "screen_id": link.screen_id,
                "status_id": getattr(link, "status_id", None),
            }
            for link in existing_links
        ]

        try:
            if replace:
                for link in list(existing_links):
                    if link.screen_id not in target_screen_ids:
                        self.db.delete(link)
                self.perm_repo.flush()

            for pid, per_item_status in ordered_entries:
                scr = screens_by_pid[pid]
                existing_link = links_by_screen_id.get(scr.id)
                resolved_status = per_item_status or default_new_status

                if existing_link:
                    if hasattr(existing_link, "status_id") and resolved_status:
                        existing_link.status_id = resolved_status.id
                else:
                    new_link_kwargs = {
                        "role_id": role.id,
                        "screen_id": scr.id,
                    }
                    if hasattr(RoleScreen, "status_id") and resolved_status:
                        new_link_kwargs["status_id"] = resolved_status.id
                    new_link = RoleScreen(**new_link_kwargs)
                    self.db.add(new_link)
                    links_by_screen_id[scr.id] = new_link

            self.perm_repo.flush()

            final_links = (
                self.db.query(RoleScreen)
                .filter(RoleScreen.role_id == role.id)
                .all()
            )

            if operator:
                self.audit_repo.create(
                    user_id=operator.id,
                    affected_table="tb_role_screens",
                    record_id=role.id,
                    action="UPDATE",
                    old_data={"role_code": role.code, "screens": old_snapshot},
                    new_data={
                        "role_code": role.code,
                        "screen_public_ids": target_pids,
                        "replace": replace,
                    },
                    ip_address=ip_address,
                    notes=f"Atualização de telas vinculadas ao perfil {role.code}",
                )

            self.perm_repo.commit()
        except Exception:
            self.perm_repo.rollback()
            raise

        screen_ids_to_load = [lnk.screen_id for lnk in final_links]
        loaded_screens = (
            self.db.query(Screen).filter(Screen.id.in_(screen_ids_to_load)).all()
            if screen_ids_to_load
            else []
        )
        screens_by_id = {s.id: s for s in loaded_screens}

        status_ids_to_load = [
            getattr(lnk, "status_id", None)
            for lnk in final_links
            if getattr(lnk, "status_id", None) is not None
        ]
        loaded_statuses = (
            self.db.query(Status).filter(Status.id.in_(status_ids_to_load)).all()
            if status_ids_to_load
            else []
        )
        statuses_by_id = {st.id: st for st in loaded_statuses}

        responses: List[RoleScreenLinkResponse] = []
        for lnk in final_links:
            scr = screens_by_id.get(lnk.screen_id)
            if not scr:
                continue
            st_id = getattr(lnk, "status_id", None)
            st_obj = statuses_by_id.get(st_id) if st_id is not None else None
            responses.append(
                RoleScreenLinkResponse(
                    screen_public_id=scr.public_id,
                    screen_code=scr.code,
                    screen_name=scr.name,
                    status_public_id=st_obj.public_id if st_obj else None,
                    status_code=st_obj.code if st_obj else None,
                    status_name=st_obj.name if st_obj else None,
                )
            )

        responses.sort(key=lambda r: r.screen_code)
        return responses

    def delete_role(
        self,
        role_public_id: str,
        operator: Optional[User] = None,
        ip_address: Optional[str] = None,
    ) -> None:
        role = self.perm_repo.get_role_by_public_id(role_public_id)
        if not role:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Perfil de acesso não encontrado.",
            )

        if role.is_system:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Perfis nativos do sistema não podem ser removidos.",
            )

        active_users = getattr(role, "user_roles", None) or []
        if active_users:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Não é possível remover um perfil com operadores vinculados.",
            )

        delete_status = self.status_repo.get_delete_status("tb_roles")
        if not delete_status:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Status 'DELETE' não configurado para tb_roles.",
            )

        old_snapshot = {
            "code": role.code,
            "name": role.name,
            "status_id": role.status_id,
            "status_code": role.status.code if role.status else None,
        }

        try:
            role.status_id = delete_status.id

            if operator:
                self.audit_repo.create(
                    user_id=operator.id,
                    affected_table="tb_roles",
                    record_id=role.id,
                    action="DELETE",
                    old_data=old_snapshot,
                    new_data={
                        "code": role.code,
                        "name": role.name,
                        "status_id": delete_status.id,
                        "status_code": delete_status.code,
                    },
                    ip_address=ip_address,
                    notes=f"Exclusão lógica (soft delete) do perfil {role.code}",
                )

            self.perm_repo.commit()
        except Exception:
            self.perm_repo.rollback()
            raise

    # ==========================================
    # Acessos e Exceções por Usuário do Sistema
    # ==========================================

    def search_user_accesses_paginated(
        self, params: SystemUserAccessFilterParams
    ) -> SystemUserAccessPaginatedData:
        items, total_items = self.perm_repo.search_user_accesses_paginated(params)
        effective_page_size = (
            max(1, total_items) if params.all else max(1, params.page_size)
        )
        total_pages = max(1, math.ceil(total_items / effective_page_size))
        current_page = 1 if params.all else params.page

        return SystemUserAccessPaginatedData(
            items=[self._serialize_user_access_table(item) for item in items],
            pagination=PaginationMeta(
                page=current_page,
                page_size=effective_page_size,
                total_items=total_items,
                total_pages=total_pages,
                has_next=current_page < total_pages,
                has_previous=current_page > 1,
            ),
        )

    def get_user_access(self, user_public_id: str) -> SystemUserAccessDetailResponse:
        sys_user = self.perm_repo.get_system_user_by_user_public_id(user_public_id)
        if not sys_user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Operador do sistema não encontrado.",
            )
        return self._serialize_user_access_detail(sys_user)

    def update_user_access(
        self,
        user_public_id: str,
        payload: SystemUserAccessUpdatePayload,
        operator: Optional[User] = None,
        ip_address: Optional[str] = None,
    ) -> SystemUserAccessDetailResponse:
        sys_user = self.perm_repo.get_system_user_by_user_public_id(user_public_id)
        if not sys_user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Operador do sistema não encontrado.",
            )

        old_extracted = self._extract_user_access_data(sys_user)
        old_snapshot = {
            "role_code": old_extracted["role"].code if old_extracted["role"] else None,
            "allow_permissions": old_extracted["allow_permissions"],
            "deny_permissions": old_extracted["deny_permissions"],
        }

        target_role: Optional[Role] = None
        if payload.role_public_id:
            target_role = self.perm_repo.get_role_by_public_id(payload.role_public_id)
            if not target_role:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Perfil de acesso informado não encontrado.",
                )

        allow_codes = list(
            dict.fromkeys(c.strip() for c in payload.allow_permissions if c and c.strip())
        )
        deny_codes = list(
            dict.fromkeys(c.strip() for c in payload.deny_permissions if c and c.strip())
        )

        overlap = set(allow_codes).intersection(deny_codes)
        if overlap:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Conflito de permissão (ALLOW e DENY simultâneos): {', '.join(sorted(overlap))}.",
            )

        allow_perms = self._resolve_permissions_by_codes(allow_codes)
        deny_perms = self._resolve_permissions_by_codes(deny_codes)

        try:
            sys_user.user_roles.clear()
            sys_user.user_permissions.clear()
            self.perm_repo.flush()

            if target_role:
                sys_user.user_roles.append(
                    SystemUserRole(
                        system_user_id=sys_user.id,
                        role_id=target_role.id,
                        assigned_by=operator.id if operator else None,
                    )
                )

            for perm in allow_perms:
                sys_user.user_permissions.append(
                    SystemUserPermission(
                        system_user_id=sys_user.id,
                        permission_id=perm.id,
                        effect="ALLOW",
                        assigned_by=operator.id if operator else None,
                    )
                )

            for perm in deny_perms:
                sys_user.user_permissions.append(
                    SystemUserPermission(
                        system_user_id=sys_user.id,
                        permission_id=perm.id,
                        effect="DENY",
                        assigned_by=operator.id if operator else None,
                    )
                )

            if operator:
                self.audit_repo.create(
                    user_id=operator.id,
                    affected_table="tb_system_users",
                    record_id=sys_user.id,
                    action="UPDATE",
                    old_data=old_snapshot,
                    new_data={
                        "role_code": target_role.code if target_role else None,
                        "allow_permissions": allow_codes,
                        "deny_permissions": deny_codes,
                    },
                    ip_address=ip_address,
                    notes=f"Atualização de permissões do operador {sys_user.email}",
                )

            self.perm_repo.commit()
        except Exception:
            self.perm_repo.rollback()
            raise

        updated = self.perm_repo.get_system_user_by_user_public_id(user_public_id)
        if not updated:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Falha ao recuperar acessos atualizados do operador.",
            )
        return self._serialize_user_access_detail(updated)