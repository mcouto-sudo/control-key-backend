from typing import Dict, List, Optional, Set
from fastapi import HTTPException, status
from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from app.models.permission import Screen
from app.models.user import SystemUser, User
from app.repositories.audit_log_repository import AuditLogRepository
from app.repositories.screen_repository import ScreenRepository
from app.repositories.status_repository import StatusRepository
from app.schemas.screen_schema import (
    ScreenCreatePayload,
    ScreenItemResponse,
    ScreenMenuNodeResponse,
    ScreenModuleGroupResponse,
    ScreenUpdatePayload,
    UserEffectiveScreensData,
)

MODULE_LABELS: Dict[str, str] = {
    "movements": "Movimentações",
    "keys": "Chaves",
    "collaborators": "Colaboradores",
    "permissions": "Permissões e Perfis",
    "reports": "Relatórios",
    "settings": "Configurações",
}


class ScreenService:
    def __init__(self, db: Session):
        self.db = db
        self.screen_repo = ScreenRepository(db)
        self.status_repo = StatusRepository(db)
        self.audit_repo = AuditLogRepository(db)

    @staticmethod
    def _is_admin_operator(system_user: SystemUser) -> bool:
        user_roles = getattr(system_user, "user_roles", None) or []
        return any(
            getattr(ur, "role", None) is not None
            and (getattr(ur.role, "code", "") or "").strip().upper() == "ADMIN"
            for ur in user_roles
        )

    def _serialize_screen(self, screen: Screen) -> ScreenItemResponse:
        return ScreenItemResponse(
            public_id=screen.public_id,
            code=screen.code,
            name=screen.name,
            route=screen.route,
            icon=screen.icon,
            module=screen.module,
            sort_order=screen.sort_order,
            is_visible=screen.is_visible,
            parent_public_id=screen.parent.public_id if screen.parent else None,
            permission_code=screen.permission.code if screen.permission else None,
            status_public_id=screen.status.public_id if screen.status else None,
            status_code=screen.status.code if screen.status else None,
            status_name=screen.status.name if screen.status else None,
            status_color=screen.status.color if screen.status else None,
            created_at=screen.created_at,
        )

    def _build_menu_tree(
        self, screens: List[Screen]
    ) -> List[ScreenMenuNodeResponse]:
        ordered = sorted(screens, key=lambda s: (s.sort_order, s.id))
        nodes_by_id: Dict[int, ScreenMenuNodeResponse] = {}

        for scr in ordered:
            nodes_by_id[scr.id] = ScreenMenuNodeResponse(
                public_id=scr.public_id,
                code=scr.code,
                name=scr.name,
                route=scr.route,
                icon=scr.icon,
                module=scr.module,
                sort_order=scr.sort_order,
                is_visible=scr.is_visible,
                permission_code=screen_perm if (screen_perm := (scr.permission.code if scr.permission else None)) else None,
                children=[],
            )

        roots: List[ScreenMenuNodeResponse] = []
        for scr in ordered:
            node = nodes_by_id[scr.id]
            if scr.parent_id and scr.parent_id in nodes_by_id:
                nodes_by_id[scr.parent_id].children.append(node)
            else:
                roots.append(node)

        return roots

    def _compute_effective_screens(
        self, system_user: SystemUser, user_public_id: str
    ) -> UserEffectiveScreensData:
        active_screens = self.screen_repo.list_all(include_inactive=False)
        screens_by_code = {s.code: s for s in active_screens}
        is_admin = self._is_admin_operator(system_user)

        if is_admin:
            role_screen_codes: Set[str] = set(screens_by_code.keys())
        else:
            role_ids = self.screen_repo.get_user_role_ids(system_user.id)
            inherited = self.screen_repo.get_screen_codes_for_roles(role_ids)
            role_screen_codes = inherited & set(screens_by_code.keys())

        allow_codes: List[str] = []
        deny_codes: List[str] = []
        for code, effect in self.screen_repo.get_user_screen_overrides(
            system_user.id
        ):
            if code not in screens_by_code:
                continue
            if effect == "ALLOW":
                allow_codes.append(code)
            elif effect == "DENY":
                deny_codes.append(code)

        effective_codes = (role_screen_codes | set(allow_codes)) - set(deny_codes)
        effective_perm_codes = (
            self.screen_repo.get_user_effective_permission_codes(system_user)
        )

        final_screens: List[Screen] = []
        for scr in active_screens:
            if scr.code not in effective_codes:
                continue
            if (
                not is_admin
                and scr.permission
                and scr.permission.code not in effective_perm_codes
            ):
                continue
            final_screens.append(scr)

        menu_tree = self._build_menu_tree([s for s in final_screens if s.is_visible])

        return UserEffectiveScreensData(
            user_public_id=user_public_id,
            role_screen_codes=sorted(role_screen_codes),
            allow_screens=sorted(allow_codes),
            deny_screens=sorted(deny_codes),
            effective_screen_codes=[s.code for s in final_screens],
            menu_tree=menu_tree,
        )

    # ------------------------------------------------------------------------
    # CRUD de Telas
    # ------------------------------------------------------------------------
    def list_screens_grouped(
        self, include_inactive: bool = False
    ) -> List[ScreenModuleGroupResponse]:
        screens = self.screen_repo.list_all(include_inactive=include_inactive)
        grouped: Dict[str, List[ScreenItemResponse]] = {}

        for scr in screens:
            grouped.setdefault(scr.module, []).append(
                self._serialize_screen(scr)
            )

        return [
            ScreenModuleGroupResponse(
                module=mod,
                module_label=MODULE_LABELS.get(
                    mod, mod.replace("_", " ").title()
                ),
                screens=items,
            )
            for mod, items in grouped.items()
        ]

    def get_my_menu_tree(self, operator: User) -> List[ScreenMenuNodeResponse]:
        system_user = self.screen_repo.get_system_user_by_user_id(operator.id)
        if not system_user:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Usuário não possui perfil de operador do sistema.",
            )
        result = self._compute_effective_screens(
            system_user=system_user,
            user_public_id=operator.public_id,
        )
        return result.menu_tree

    def create_screen(
        self, payload: ScreenCreatePayload, operator: User
    ) -> ScreenItemResponse:
        if self.screen_repo.get_by_code(payload.code.strip()):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Já existe uma tela com o código '{payload.code}'.",
            )

        if self.screen_repo.get_by_route(payload.route.strip()):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Já existe uma tela para a rota '{payload.route}'.",
            )

        parent_id: Optional[int] = None
        if payload.parent_public_id:
            parent = self.screen_repo.get_by_public_id(payload.parent_public_id)
            if not parent:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Tela pai não encontrada.",
                )
            parent_id = parent.id

        permission_id: Optional[int] = None
        if payload.permission_code:
            perm = self.screen_repo.get_permission_by_code(
                payload.permission_code
            )
            if not perm:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Permissão '{payload.permission_code}' não encontrada.",
                )
            permission_id = perm.id

        status_obj = None
        if payload.status_public_id:
            status_obj = self.status_repo.get_by_public_id(
                payload.status_public_id
            )
        if not status_obj:
            status_obj = self.status_repo.get_by_entity_and_code(
                entity="screen", code="ACTIVE"
            )
        if not status_obj:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Status padrão ('screen' / 'ACTIVE') não encontrado.",
            )

        screen = Screen(
            code=payload.code.strip(),
            name=payload.name.strip(),
            route=payload.route.strip(),
            icon=payload.icon,
            module=payload.module.strip(),
            parent_id=parent_id,
            permission_id=permission_id,
            sort_order=payload.sort_order,
            is_visible=payload.is_visible,
            status_id=status_obj.id,
        )
        self.screen_repo.create(screen)

        self.audit_repo.create_log(
            user_id=operator.id,
            affected_table="tb_screens",
            record_id=screen.id,
            action="INSERT",
            new_data={
                "code": screen.code,
                "name": screen.name,
                "route": screen.route,
                "module": screen.module,
            },
            notes=f"Tela '{screen.name}' cadastrada.",
        )

        self.db.commit()
        created = self.screen_repo.get_by_public_id(screen.public_id)
        return self._serialize_screen(created or screen)

    def update_screen(
        self,
        screen_public_id: str,
        payload: ScreenUpdatePayload,
        operator: User,
    ) -> ScreenItemResponse:
        screen = self.screen_repo.get_by_public_id(screen_public_id)
        if not screen:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Tela não encontrada.",
            )

        data = payload.model_dump(exclude_unset=True)
        old_snapshot = {
            "code": screen.code,
            "name": screen.name,
            "route": screen.route,
            "module": screen.module,
            "is_visible": screen.is_visible,
        }

        if "code" in data and data["code"] != screen.code:
            if self.screen_repo.get_by_code(data["code"].strip()):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Já existe outra tela com o código '{data['code']}'.",
                )
            screen.code = data["code"].strip()

        if "route" in data and data["route"] != screen.route:
            if self.screen_repo.get_by_route(data["route"].strip()):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Já existe outra tela para a rota '{data['route']}'.",
                )
            screen.route = data["route"].strip()

        if "parent_public_id" in data:
            if data["parent_public_id"] is None:
                screen.parent_id = None
            else:
                parent = self.screen_repo.get_by_public_id(
                    data["parent_public_id"]
                )
                if not parent:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Tela pai não encontrada.",
                    )
                if parent.id == screen.id:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Uma tela não pode ser pai de si mesma.",
                    )
                screen.parent_id = parent.id

        if "permission_code" in data:
            if data["permission_code"] is None:
                screen.permission_id = None
            else:
                perm = self.screen_repo.get_permission_by_code(
                    data["permission_code"]
                )
                if not perm:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail=f"Permissão '{data['permission_code']}' não encontrada.",
                    )
                screen.permission_id = perm.id

        if "status_public_id" in data and data["status_public_id"]:
            status_obj = self.status_repo.get_by_public_id(
                data["status_public_id"]
            )
            if not status_obj:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Status não encontrado.",
                )
            screen.status_id = status_obj.id

        for field in ("name", "icon", "module", "sort_order", "is_visible"):
            if field in data:
                setattr(screen, field, data[field])

        self.audit_repo.create_log(
            user_id=operator.id,
            affected_table="tb_screens",
            record_id=screen.id,
            action="UPDATE",
            old_data=old_snapshot,
            new_data={
                "code": screen.code,
                "name": screen.name,
                "route": screen.route,
                "module": screen.module,
                "is_visible": screen.is_visible,
            },
            notes=f"Tela '{screen.name}' atualizada.",
        )

        self.db.commit()
        updated = self.screen_repo.get_by_public_id(screen.public_id)
        return self._serialize_screen(updated or screen)

    # ------------------------------------------------------------------------
    # Perfis x Telas e Exceções por Operador
    # ------------------------------------------------------------------------
    def get_role_screens(self, role_public_id: str) -> List[str]:
        role = self.screen_repo.get_role_by_public_id(role_public_id)
        if not role:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Perfil de acesso não encontrado.",
            )
        return self.screen_repo.get_role_screen_codes(role.id)

    def sync_role_screens(
        self, role_public_id: str, screen_codes: List[str], operator: User
    ) -> List[str]:
        role = self.screen_repo.get_role_by_public_id(role_public_id)
        if not role:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Perfil de acesso não encontrado.",
            )

        requested = set(screen_codes)
        screens = self.screen_repo.get_by_codes(list(requested))
        if len(screens) != len(requested):
            missing = sorted(requested - {s.code for s in screens})
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Códigos de tela inválidos: {', '.join(missing)}",
            )

        old_codes = self.screen_repo.get_role_screen_codes(role.id)
        self.screen_repo.replace_role_screens(
            role_id=role.id,
            screen_ids=[s.id for s in screens],
        )

        self.audit_repo.create_log(
            user_id=operator.id,
            affected_table="tb_role_screens",
            record_id=role.id,
            action="UPDATE",
            old_data={"screen_codes": old_codes},
            new_data={"screen_codes": sorted(requested)},
            notes=f"Telas do perfil '{role.name}' atualizadas.",
        )

        self.db.commit()
        return sorted(requested)

    def assign_role_screens_by_public_ids(
        self,
        role_public_id: str,
        payload: Optional[object] = None,
        operator: Optional[User] = None,
        ip_address: Optional[str] = None,
        *,
        screen_public_ids: Optional[List[str]] = None,
        items: Optional[List[object]] = None,
        status_code: Optional[str] = None,
        status_public_id: Optional[str] = None,
        replace: Optional[bool] = None,
    ) -> List[dict]:
        role = self.screen_repo.get_role_by_public_id(role_public_id)
        if not role:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Perfil de acesso não encontrado.",
            )

        if isinstance(payload, dict):
            p_ids = payload.get("screen_public_ids")
            p_items = payload.get("items")
            p_replace = payload.get("replace")
            p_status_code = payload.get("status_code")
            p_status_public_id = payload.get("status_public_id")
        elif payload is not None:
            p_ids = getattr(payload, "screen_public_ids", None)
            p_items = getattr(payload, "items", None)
            p_replace = getattr(payload, "replace", None)
            p_status_code = getattr(payload, "status_code", None)
            p_status_public_id = getattr(payload, "status_public_id", None)
        else:
            p_ids = None
            p_items = None
            p_replace = None
            p_status_code = None
            p_status_public_id = None

        raw_ids = screen_public_ids if screen_public_ids is not None else p_ids
        raw_items = items if items is not None else p_items
        replace_existing = bool(replace if replace is not None else (p_replace or False))
        default_status_code = status_code if status_code is not None else p_status_code
        default_status_public_id = (
            status_public_id if status_public_id is not None else p_status_public_id
        )

        target_ids: List[str] = []
        if isinstance(raw_ids, list):
            target_ids.extend(
                str(pid).strip() for pid in raw_ids if str(pid or "").strip()
            )
        if isinstance(raw_items, list):
            for entry in raw_items:
                pid = (
                    entry.get("screen_public_id")
                    if isinstance(entry, dict)
                    else getattr(entry, "screen_public_id", None)
                )
                if str(pid or "").strip():
                    target_ids.append(str(pid).strip())

        unique_ids = list(dict.fromkeys(target_ids))

        all_screens = self.screen_repo.list_all(include_inactive=True)
        screens_by_public_id = {s.public_id: s for s in all_screens}

        missing_ids = [pid for pid in unique_ids if pid not in screens_by_public_id]
        if missing_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Telas não encontradas para os public_ids: {', '.join(missing_ids)}",
            )

        selected_screens = [screens_by_public_id[pid] for pid in unique_ids]

        status_obj = None
        if default_status_public_id:
            status_obj = self.status_repo.get_by_public_id(
                str(default_status_public_id)
            )
            if not status_obj:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Status informado não encontrado.",
                )
        elif default_status_code:
            code_upper = str(default_status_code).strip().upper()
            status_obj = self.status_repo.get_by_name_and_entity(
                name=code_upper, entity="role_screen"
            ) or self.status_repo.get_by_name_and_entity(
                name=code_upper, entity="screen"
            )

        old_codes = self.screen_repo.get_role_screen_codes(role.id)

        if replace_existing:
            new_screen_ids = [s.id for s in selected_screens]
        else:
            existing_codes = set(old_codes)
            existing_screens = [
                s for s in all_screens if s.code in existing_codes
            ]
            merged_by_id = {s.id: s for s in existing_screens}
            for scr in selected_screens:
                merged_by_id[scr.id] = scr
            new_screen_ids = list(merged_by_id.keys())

        self.screen_repo.replace_role_screens(
            role_id=role.id,
            screen_ids=new_screen_ids,
        )

        if status_obj is not None and selected_screens:
            stmt = text(
                """
                UPDATE tb_role_screens
                SET status_id = :status_id
                WHERE role_id = :role_id
                  AND screen_id IN :screen_ids
                """
            ).bindparams(bindparam("screen_ids", expanding=True))
            self.db.execute(
                stmt,
                {
                    "status_id": status_obj.id,
                    "role_id": role.id,
                    "screen_ids": [s.id for s in selected_screens],
                },
            )

        new_codes = sorted(
            {s.code for s in all_screens if s.id in set(new_screen_ids)}
        )

        create_audit = getattr(self.audit_repo, "create", None) or getattr(
            self.audit_repo, "create_log", None
        )
        if callable(create_audit):
            create_audit(
                user_id=operator.id if operator else None,
                affected_table="tb_role_screens",
                record_id=role.id,
                action="UPDATE",
                old_data={"screen_codes": old_codes},
                new_data={"screen_codes": new_codes},
                ip_address=ip_address,
                notes=f"Telas do perfil '{role.name}' atualizadas via screen_public_ids.",
            )

        self.db.commit()

        return [
            {
                "screen_public_id": scr.public_id,
                "screen_code": scr.code,
                "screen_name": scr.name,
                "status_public_id": status_obj.public_id if status_obj else None,
                "status_code": status_obj.code if status_obj else None,
                "status_name": status_obj.name if status_obj else None,
            }
            for scr in selected_screens
        ]

    def get_user_effective_screens(
        self, user_public_id: str
    ) -> UserEffectiveScreensData:
        target_sys_user = self.screen_repo.get_system_user_by_user_public_id(
            user_public_id
        )
        if not target_sys_user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Operador do sistema não encontrado.",
            )
        return self._compute_effective_screens(
            system_user=target_sys_user,
            user_public_id=user_public_id,
        )

    def sync_user_screens(
        self,
        user_public_id: str,
        allow_screens: List[str],
        deny_screens: List[str],
        operator: User,
    ) -> UserEffectiveScreensData:
        target_sys_user = self.screen_repo.get_system_user_by_user_public_id(
            user_public_id
        )
        if not target_sys_user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Operador do sistema não encontrado.",
            )

        allow_set = set(allow_screens)
        deny_set = set(deny_screens)
        overlap = allow_set & deny_set
        if overlap:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"As telas não podem estar em ALLOW e DENY simultaneamente: {', '.join(sorted(overlap))}",
            )

        all_requested = list(allow_set | deny_set)
        screens = self.screen_repo.get_by_codes(all_requested)
        screens_map = {s.code: s for s in screens}
        if len(screens_map) != len(all_requested):
            missing = sorted(set(all_requested) - set(screens_map.keys()))
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Códigos de tela inválidos: {', '.join(missing)}",
            )

        self.screen_repo.replace_user_screen_overrides(
            system_user_id=target_sys_user.id,
            allow_screen_ids=[screens_map[c].id for c in allow_set],
            deny_screen_ids=[screens_map[c].id for c in deny_set],
            assigned_by_user_id=operator.id,
        )

        self.audit_repo.create_log(
            user_id=operator.id,
            affected_table="tb_system_user_screens",
            record_id=target_sys_user.id,
            action="UPDATE",
            new_data={
                "allow_screens": sorted(allow_set),
                "deny_screens": sorted(deny_set),
            },
            notes=f"Exceções de telas atualizadas para operador '{user_public_id}'.",
        )

        self.db.commit()
        return self._compute_effective_screens(
            system_user=target_sys_user,
            user_public_id=user_public_id,
        )