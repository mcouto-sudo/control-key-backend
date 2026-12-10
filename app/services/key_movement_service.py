import math
from datetime import datetime
from typing import List, Optional, Union

from fastapi import HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.key import Key
from app.models.key_movement import KeyMovement
from app.models.status import Status
from app.models.user import User
from app.repositories.audit_log_repository import AuditLogRepository
from app.repositories.key_movement_repository import KeyMovementRepository
from app.repositories.key_repository import KeyRepository
from app.repositories.status_repository import StatusRepository
from app.repositories.user_repository import UserRepository
from app.schemas.key_movement_schema import (
    BoardActiveMovementSummary,
    BoardKeyItemResponse,
    KeyBoardOverviewResponse,
    KeyCheckinRequest,
    KeyCheckinUpdatePayload,
    KeyCheckoutCreatePayload,
    KeyCheckoutRequest,
    KeyMovementItemResponse,
    KeyMovementPaginatedResponse,
    MovementKeySummary,
    MovementUserSummary,
)
from app.services.user_service import UserService

EXCLUDED_BOARD_STATUS_CODES = {"LOST", "LOSTED", "MAINTENANCE", "DELETE"}
EXCLUDED_BOARD_STATUS_NAMES = {"perdida", "manutencao", "manutenção", "deletado"}


def _is_key_deleted(key: Key) -> bool:
    st: Optional[Status] = getattr(key, "status", None)
    if not st:
        return False
    code = (getattr(st, "code", None) or "").strip().upper()
    if code == "DELETE":
        return True
    name = (getattr(st, "name", None) or "").strip().lower()
    return name == "deletado"


def _is_key_available(key: Key) -> bool:
    if _is_key_deleted(key):
        return False
    st: Optional[Status] = getattr(key, "status", None)
    if not st:
        return False
    code = (getattr(st, "code", None) or "").strip().upper()
    if code:
        return code in {"AVAILABLE", "DISPONIVEL"}
    name = (getattr(st, "name", None) or "").strip().lower()
    return name in {"available", "disponivel", "disponível"}


def _is_key_hidden_from_board(key: Key) -> bool:
    st: Optional[Status] = getattr(key, "status", None)
    if not st:
        return False
    code = (getattr(st, "code", None) or "").strip().upper()
    if code in EXCLUDED_BOARD_STATUS_CODES:
        return True
    name = (getattr(st, "name", None) or "").strip().lower()
    return name in EXCLUDED_BOARD_STATUS_NAMES


class KeyMovementService:
    def __init__(self, db: Session):
        self.db = db
        self.movement_repo = KeyMovementRepository(db)
        self.key_repo = KeyRepository(db)
        self.status_repo = StatusRepository(db)
        self.audit_repo = AuditLogRepository(db)
        self.user_repo = UserRepository(db)

    def _resolve_status(
        self,
        entity: str,
        codes: List[str],
        names: List[str],
    ) -> Optional[Status]:
        upper_codes = [c.upper() for c in codes]
        lower_names = [n.lower() for n in names]

        return (
            self.db.query(Status)
            .filter(
                func.lower(func.coalesce(Status.entity, "")) == entity.lower(),
                func.upper(func.coalesce(Status.code, "")) != "DELETE",
                or_(
                    func.upper(func.coalesce(Status.code, "")).in_(upper_codes),
                    func.lower(func.coalesce(Status.name, "")).in_(lower_names),
                ),
            )
            .first()
        )

    def _resolve_movement_user(self, user_public_id: str) -> User:
        clean_id = (user_public_id or "").strip()
        if not clean_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Colaborador não informado.",
            )

        # Fallback por matrícula vindo do SSO ("sso:reg:<matricula>")
        if clean_id.startswith("sso:reg:"):
            matricula = clean_id.removeprefix("sso:reg:").strip()
            user_dto = UserService(self.db).find_or_provision_by_registration(matricula)
            user = self.user_repo.get_by_public_id(user_dto.public_id)
            if user:
                return user

        # Provisionamento automático por CPF vindo do SSO ("sso:<cpf>")
        if clean_id.startswith("sso:"):
            cpf = clean_id.removeprefix("sso:").strip()
            user_dto = UserService(self.db).find_or_provision_by_cpf(cpf)
            user = self.user_repo.get_by_public_id(user_dto.public_id)
            if user:
                return user

        user = self.user_repo.get_by_public_id(clean_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Colaborador não encontrado.",
            )
        return user

    def _serialize_user(self, user: Optional[User]) -> Optional[MovementUserSummary]:
        if not user:
            return None

        requester_profile = getattr(user, "requester", None) or getattr(
            user, "requester_profile", None
        )
        department = getattr(requester_profile, "department", None)

        return MovementUserSummary(
            public_id=user.public_id,
            registration_number=user.registration_number,
            name=user.name,
            phone=getattr(requester_profile, "phone", None),
            department_name=getattr(department, "name", None),
        )

    def _serialize_movement(self, mov: KeyMovement) -> KeyMovementItemResponse:
        key_obj: Optional[Key] = getattr(mov, "key", None)
        requester_obj: Optional[User] = getattr(
            mov, "requester_user", None
        ) or getattr(mov, "requester", None)
        operator_obj: Optional[User] = getattr(
            mov, "operator_user", None
        ) or getattr(mov, "operator", None)
        return_user_obj: Optional[User] = getattr(mov, "return_user", None)
        return_operator_obj: Optional[User] = getattr(
            mov, "return_operator_user", None
        )
        status_obj: Optional[Status] = getattr(mov, "status", None)

        key_summary = None
        if key_obj:
            key_summary = MovementKeySummary(
                public_id=key_obj.public_id,
                identifier_code=key_obj.identifier_code,
                room_name=key_obj.room_name,
                block_name=key_obj.block.name if key_obj.block else None,
                floor_name=key_obj.floor.name if key_obj.floor else None,
                department_name=key_obj.department.name if key_obj.department else None,
            )

        return KeyMovementItemResponse(
            public_id=mov.public_id,
            key_public_id=key_obj.public_id if key_obj else "",
            key=key_summary,
            checkout_time=mov.checkout_time,
            requester_user_public_id=(
                requester_obj.public_id if requester_obj else ""
            ),
            requester_user=self._serialize_user(requester_obj),
            operator_user_public_id=(
                operator_obj.public_id if operator_obj else ""
            ),
            operator_user=self._serialize_user(operator_obj),
            checkin_time=mov.checkin_time,
            return_user_public_id=(
                return_user_obj.public_id if return_user_obj else None
            ),
            return_user=self._serialize_user(return_user_obj),
            return_operator_user_public_id=(
                return_operator_obj.public_id if return_operator_obj else None
            ),
            return_operator_user=self._serialize_user(return_operator_obj),
            status_public_id=status_obj.public_id if status_obj else None,
            status_code=getattr(status_obj, "code", None) if status_obj else None,
            status_name=status_obj.name if status_obj else None,
            status_color=getattr(status_obj, "color", None) if status_obj else None,
            notes=mov.notes,
        )

    def _get_active_movement_summary(
        self, key: Key
    ) -> Optional[BoardActiveMovementSummary]:
        movements = getattr(key, "movements", None) or []
        open_movements = [
            m for m in movements if getattr(m, "checkin_time", None) is None
        ]

        if open_movements:
            open_movements.sort(
                key=lambda m: getattr(m, "checkout_time", None) or datetime.min,
                reverse=True,
            )
            active = open_movements[0]
        else:
            active = self.movement_repo.get_open_movement_by_key_id(key.id)

        if not active:
            return None

        requester = getattr(active, "requester_user", None) or getattr(
            active, "requester", None
        )
        if not requester and getattr(active, "requester_user_id", None):
            requester = (
                self.db.query(User)
                .filter(User.id == active.requester_user_id)
                .first()
            )

        requester_profile = (
            getattr(requester, "requester", None)
            or getattr(requester, "requester_profile", None)
            if requester
            else None
        )

        checkout_raw = getattr(active, "checkout_time", None)
        checkout_str = (
            checkout_raw.isoformat()
            if hasattr(checkout_raw, "isoformat")
            else str(checkout_raw or "")
        )

        return BoardActiveMovementSummary(
            public_id=active.public_id,
            checkout_time=checkout_str,
            requester_public_id=requester.public_id if requester else "",
            requester_name=(
                requester.name if requester else "Colaborador não identificado"
            ),
            requester_registration_number=(
                requester.registration_number if requester else ""
            ),
            requester_phone=getattr(requester_profile, "phone", None),
        )

    def get_board(
        self,
        search: Optional[str] = None,
        status_filter: str = "ALL",
        top_limit: int = 10,
    ) -> KeyBoardOverviewResponse:
        pickup_map = self.movement_repo.get_pickup_counts_by_key_id()
        raw_keys = self.movement_repo.list_keys_for_board()
        keys = [k for k in raw_keys if not _is_key_hidden_from_board(k)]

        ranked_counts = sorted(
            [pickup_map.get(k.id, 0) for k in keys if pickup_map.get(k.id, 0) > 0],
            reverse=True,
        )
        most_picked_threshold = (
            max(2, ranked_counts[min(top_limit - 1, len(ranked_counts) - 1)])
            if ranked_counts
            else 2
        )

        serialized_all: List[BoardKeyItemResponse] = []
        for k in keys:
            status_name = k.status.name if k.status else None
            status_code = getattr(k.status, "code", None) if k.status else None
            status_color = getattr(k.status, "color", None) if k.status else None
            active_mov = self._get_active_movement_summary(k)
            is_available = _is_key_available(k) and (active_mov is None)
            is_currently_picked = not is_available
            count = pickup_map.get(k.id, 0)
            is_most_picked = count >= most_picked_threshold and count > 0

            serialized_all.append(
                BoardKeyItemResponse(
                    public_id=k.public_id,
                    identifier_code=k.identifier_code,
                    key_number=getattr(k, "key_number", None),
                    room_name=k.room_name,
                    has_copy=bool(getattr(k, "has_copy", False)),
                    block_public_id=k.block.public_id if k.block else None,
                    block_name=k.block.name if k.block else None,
                    floor_public_id=k.floor.public_id if k.floor else None,
                    floor_name=k.floor.name if k.floor else None,
                    department_public_id=(
                        k.department.public_id if k.department else None
                    ),
                    department_name=k.department.name if k.department else None,
                    status_public_id=k.status.public_id if k.status else None,
                    status_code=status_code,
                    status_name=status_name,
                    status_color=status_color,
                    notes=getattr(k, "notes", None),
                    pickup_count=count,
                    is_currently_picked=is_currently_picked,
                    is_most_picked=is_most_picked,
                    active_movement=active_mov,
                )
            )

        normalized_filter = (status_filter or "ALL").strip()
        query_term = (search or "").strip().lower()

        filtered: List[BoardKeyItemResponse] = []
        for item in serialized_all:
            if normalized_filter == "available" and item.is_currently_picked:
                continue
            if normalized_filter == "checked_out" and not item.is_currently_picked:
                continue

            if query_term:
                haystack = " ".join(
                    filter(
                        None,
                        [
                            item.identifier_code,
                            item.key_number,
                            item.room_name,
                            item.block_name,
                            item.floor_name,
                            item.department_name,
                            item.active_movement.requester_name
                            if item.active_movement
                            else None,
                            item.active_movement.requester_registration_number
                            if item.active_movement
                            else None,
                        ],
                    )
                ).lower()
                if query_term not in haystack:
                    continue

            filtered.append(item)

        sorted_board_keys = sorted(
            filtered,
            key=lambda x: (
                0 if x.is_currently_picked else 1,
                -x.pickup_count,
                x.identifier_code or "",
            ),
        )

        currently_picked_keys = sorted(
            [item for item in serialized_all if item.is_currently_picked],
            key=lambda x: (-x.pickup_count, x.identifier_code or ""),
        )[:top_limit]

        most_picked_keys = sorted(
            [item for item in serialized_all if item.pickup_count > 0],
            key=lambda x: (-x.pickup_count, x.identifier_code or ""),
        )[:top_limit]

        return KeyBoardOverviewResponse(
            currently_picked_keys=currently_picked_keys,
            most_picked_keys=most_picked_keys,
            keys=sorted_board_keys,
        )

    def _unwrap_checkout_payload(
        self, payload: Union[KeyCheckoutCreatePayload, KeyCheckoutRequest]
    ) -> KeyCheckoutCreatePayload:
        if isinstance(payload, KeyCheckoutRequest):
            return payload.data
        return payload

    def _unwrap_checkin_payload(
        self, payload: Union[KeyCheckinUpdatePayload, KeyCheckinRequest]
    ) -> KeyCheckinUpdatePayload:
        if isinstance(payload, KeyCheckinRequest):
            return payload.data
        return payload

    def checkout_key(
        self,
        payload: Union[KeyCheckoutCreatePayload, KeyCheckoutRequest],
        operator: User,
        ip_address: Optional[str] = None,
    ) -> List[KeyMovementItemResponse]:
        data = self._unwrap_checkout_payload(payload)
        target_ids = data.key_public_ids or (
            [data.key_public_id] if isinstance(data.key_public_id, str) else []
        )

        if not target_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Nenhuma chave informada para retirada.",
            )

        requester = self._resolve_movement_user(data.requester_user_public_id)

        status_in_use = self._resolve_status(
            entity="tb_keys",
            codes=["IN_USE", "CHECKED_OUT"],
            names=["em uso", "checked_out"],
        )
        status_pending = self._resolve_status(
            entity="tb_key_movements",
            codes=["PENDING", "OPEN"],
            names=["pendente", "open", "em aberto"],
        )

        if not status_in_use or not status_pending:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Status iniciais de movimentação não configurados em tb_statuses.",
            )

        created_public_ids: List[str] = []

        for key_pub_id in target_ids:
            key = self.key_repo.get_by_public_id(key_pub_id)
            if not key:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Chave '{key_pub_id}' não encontrada.",
                )

            if not _is_key_available(key):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"A chave {key.identifier_code} não está disponível para retirada.",
                )

            existing_open = self.movement_repo.get_open_movement_by_key_id(key.id)
            if existing_open:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"A chave {key.identifier_code} já possui uma retirada em aberto.",
                )

            old_key_status = key.status.name if key.status else None
            key.status_id = status_in_use.id

            movement = KeyMovement(
                key_id=key.id,
                requester_user_id=requester.id,
                operator_user_id=operator.id,
                status_id=status_pending.id,
                notes=data.notes,
            )
            self.db.add(movement)
            self.db.flush()

            self.audit_repo.create(
                user_id=operator.id,
                affected_table="tb_key_movements",
                record_id=movement.id,
                action="INSERT",
                old_data={"key_status": old_key_status},
                new_data={
                    "key_code": key.identifier_code,
                    "requester_registration": requester.registration_number,
                    "key_status": status_in_use.name,
                },
                ip_address=ip_address,
                notes=f"Checkout da chave {key.identifier_code}",
            )

            created_public_ids.append(movement.public_id)

        self.db.commit()

        results: List[KeyMovementItemResponse] = []
        for pub_id in created_public_ids:
            created = self.movement_repo.get_by_public_id(pub_id)
            if not created:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Falha ao recuperar movimentação registrada.",
                )
            results.append(self._serialize_movement(created))

        return results

    def checkin_key(
        self,
        key_public_id: str,
        payload: Union[KeyCheckinUpdatePayload, KeyCheckinRequest],
        operator: User,
        ip_address: Optional[str] = None,
    ) -> List[KeyMovementItemResponse]:
        data = self._unwrap_checkin_payload(payload)
        target_ids = (
            data.key_public_ids
            if data.key_public_ids and len(data.key_public_ids) > 0
            else [key_public_id]
        )

        return_user = self._resolve_movement_user(data.return_user_public_id)

        status_available = self._resolve_status(
            entity="tb_keys",
            codes=["AVAILABLE"],
            names=["disponivel", "disponível", "available"],
        )
        status_returned = self._resolve_status(
            entity="tb_key_movements",
            codes=["RETURNED", "CLOSED"],
            names=["devolvido", "returned", "closed"],
        )

        if not status_available or not status_returned:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Status de devolução não configurados em tb_statuses.",
            )

        updated_public_ids: List[str] = []

        for key_pub_id in target_ids:
            key = self.key_repo.get_by_public_id(key_pub_id)
            if not key:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Chave '{key_pub_id}' não encontrada.",
                )

            open_movement = self.movement_repo.get_open_movement_by_key_id(key.id)
            if not open_movement:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Não há movimentação em aberto para a chave {key.identifier_code}.",
                )

            old_mov_status = (
                open_movement.status.name if open_movement.status else "Pendente"
            )

            open_movement.checkin_time = datetime.now()
            open_movement.return_user_id = return_user.id
            open_movement.return_operator_user_id = operator.id
            open_movement.status_id = status_returned.id
            if data.notes:
                open_movement.notes = data.notes

            key.status_id = status_available.id

            self.audit_repo.create(
                user_id=operator.id,
                affected_table="tb_key_movements",
                record_id=open_movement.id,
                action="UPDATE",
                old_data={"status": old_mov_status},
                new_data={
                    "status": status_returned.name,
                    "return_user_registration": return_user.registration_number,
                    "checkin_time": open_movement.checkin_time.isoformat(),
                },
                ip_address=ip_address,
                notes=f"Check-in da chave {key.identifier_code}",
            )

            updated_public_ids.append(open_movement.public_id)

        self.db.commit()

        results: List[KeyMovementItemResponse] = []
        for pub_id in updated_public_ids:
            updated = self.movement_repo.get_by_public_id(pub_id)
            if not updated:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Falha ao recuperar movimentação atualizada.",
                )
            results.append(self._serialize_movement(updated))

        return results

    def list_movements(
        self, page: int = 1, page_size: int = 20
    ) -> KeyMovementPaginatedResponse:
        items, total_items = self.movement_repo.list_paginated(
            page=page, page_size=page_size
        )
        total_pages = max(1, math.ceil(total_items / page_size))

        return KeyMovementPaginatedResponse(
            items=[self._serialize_movement(m) for m in items],
            pagination={
                "page": page,
                "page_size": page_size,
                "total_items": total_items,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_previous": page > 1,
            },
        )