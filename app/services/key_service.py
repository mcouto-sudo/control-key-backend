import base64
import io
import math
from typing import Dict, List, Optional

import qrcode
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.key import Key
from app.models.status import Status
from app.models.user import User
from app.repositories.audit_log_repository import AuditLogRepository
from app.repositories.key_repository import KeyRepository
from app.repositories.status_repository import StatusRepository
from app.schemas.base_schema import PaginationMeta
from app.schemas.key_schema import (
    KeyActiveMovementSummary,
    KeyCreatePayload,
    KeyItemResponse,
    KeyOnlyData,
    KeyQrCodeData,
    KeysFilterParams,
    KeysPaginatedData,
    KeyTableItemResponse,
    KeyUpdatePayload,
)

DEFAULT_AVAILABLE_STATUS_ID = 12


class KeyService:
    def __init__(self, db: Session):
        self.db = db
        self.key_repo = KeyRepository(db)
        self.status_repo = StatusRepository(db)
        self.audit_repo = AuditLogRepository(db)

    @staticmethod
    def _generate_qr_base64(identifier_code: str) -> str:
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=8,
            border=2,
        )
        qr.add_data(identifier_code.strip().upper())
        qr.make(fit=True)

        img = qr.make_image(fill_color="black", back_color="white")
        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        b64_str = base64.b64encode(buffer.getvalue()).decode("utf-8")
        return f"data:image/png;base64,{b64_str}"

    def _get_or_build_qr_code(self, key: Key) -> str:
        raw_qr = (getattr(key, "qr_code", None) or "").strip()
        if raw_qr.startswith("data:image/"):
            return raw_qr
        return self._generate_qr_base64(key.identifier_code)

    def _serialize_key_qrcode(self, key: Key) -> KeyQrCodeData:
        return KeyQrCodeData(
            public_id=key.public_id,
            identifier_code=key.identifier_code,
            key_number=getattr(key, "key_number", None),
            room_name=key.room_name,
            block_name=key.block.name if key.block else None,
            floor_name=key.floor.name if key.floor else None,
            qr_code=self._get_or_build_qr_code(key),
        )

    def _resolve_active_movement(self, key: Key) -> Optional[KeyActiveMovementSummary]:
        movements = getattr(key, "movements", None) or []
        open_movements = [
            m for m in movements if getattr(m, "checkin_time", None) is None
        ]
        if not open_movements:
            return None

        open_movements.sort(
            key=lambda m: getattr(m, "checkout_time", None),
            reverse=True,
        )
        active = open_movements[0]
        requester = getattr(active, "requester_user", None)
        requester_profile = getattr(requester, "requester", None) if requester else None

        return KeyActiveMovementSummary(
            public_id=active.public_id,
            checkout_time=active.checkout_time,
            requester_public_id=requester.public_id if requester else "",
            requester_name=(
                requester.name if requester else "Colaborador não identificado"
            ),
            requester_registration_number=(
                requester.registration_number if requester else ""
            ),
            requester_phone=getattr(requester_profile, "phone", None),
        )

    def _serialize_table_item(self, key: Key) -> KeyTableItemResponse:
        status_obj: Optional[Status] = getattr(key, "status", None)

        return KeyTableItemResponse(
            public_id=key.public_id,
            identifier_code=key.identifier_code,
            key_number=getattr(key, "key_number", None),
            room_name=key.room_name,
            notes=getattr(key, "notes", None),
            has_copy=bool(getattr(key, "has_copy", False)),
            department_name=key.department.name if key.department else None,
            block_name=key.block.name if key.block else None,
            floor_name=key.floor.name if key.floor else None,
            status_code=getattr(status_obj, "code", None) if status_obj else None,
            status_name=status_obj.name if status_obj else None,
            status_color=getattr(status_obj, "color", None) if status_obj else None,
        )

    def _serialize_key(self, key: Key) -> KeyItemResponse:
        status_obj: Optional[Status] = getattr(key, "status", None)

        return KeyItemResponse(
            public_id=key.public_id,
            identifier_code=key.identifier_code,
            qr_code=self._get_or_build_qr_code(key),
            key_number=getattr(key, "key_number", None),
            room_name=key.room_name,
            has_copy=bool(getattr(key, "has_copy", False)),
            notes=getattr(key, "notes", None),
            department_public_id=(
                key.department.public_id if key.department else None
            ),
            department_name=key.department.name if key.department else None,
            block_public_id=key.block.public_id if key.block else None,
            block_name=key.block.name if key.block else None,
            floor_public_id=key.floor.public_id if key.floor else None,
            floor_name=key.floor.name if key.floor else None,
            status_public_id=status_obj.public_id if status_obj else None,
            status_code=getattr(status_obj, "code", None) if status_obj else None,
            status_name=status_obj.name if status_obj else None,
            status_color=getattr(status_obj, "color", None) if status_obj else None,
            active_movement=self._resolve_active_movement(key),
            created_at=getattr(key, "created_at", None),
            updated_at=getattr(key, "updated_at", None),
        )

    def _resolve_relations(
        self,
        department_public_id: Optional[str],
        block_public_id: Optional[str],
        floor_public_id: Optional[str],
        status_public_id: Optional[str],
    ) -> dict:
        resolved: dict = {}

        if department_public_id:
            dept = self.key_repo.get_department_by_public_id(department_public_id)
            if not dept:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Setor/departamento não encontrado.",
                )
            resolved["department_id"] = dept.id

        if block_public_id:
            block = self.key_repo.get_block_by_public_id(block_public_id)
            if not block:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Bloco não encontrado.",
                )
            resolved["block_id"] = block.id

        if floor_public_id:
            floor = self.key_repo.get_floor_by_public_id(floor_public_id)
            if not floor:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Pavimento/andar não encontrado.",
                )
            resolved["floor_id"] = floor.id

        if status_public_id:
            st = self.status_repo.get_active_by_public_id(
                status_public_id, entity="tb_keys"
            )
            if not st:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Status da chave não encontrado.",
                )
            resolved["status_id"] = st.id

        return resolved

    def search_keys_paginated(self, params: KeysFilterParams) -> KeysPaginatedData:
        items, total_items = self.key_repo.search_paginated(params)
        effective_page_size = (
            max(1, total_items) if params.all else max(1, params.page_size)
        )
        total_pages = max(1, math.ceil(total_items / effective_page_size))
        current_page = 1 if params.all else params.page

        return KeysPaginatedData(
            items=[self._serialize_table_item(item) for item in items],
            pagination=PaginationMeta(
                page=current_page,
                page_size=effective_page_size,
                total_items=total_items,
                total_pages=total_pages,
                has_next=current_page < total_pages,
                has_previous=current_page > 1,
            ),
        )

    def get_key_stats(self) -> Dict[str, int]:
        return self.key_repo.get_stats()

    def get_key(self, key_public_id: str) -> KeyItemResponse:
        key = self.key_repo.get_by_public_id(key_public_id)
        if not key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chave não encontrada.",
            )
        return self._serialize_key(key)

    def get_key_qrcode(self, key_public_id: str) -> KeyQrCodeData:
        key = self.key_repo.get_qrcode_by_public_id(key_public_id)
        if not key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chave não encontrada.",
            )

        return self._serialize_key_qrcode(key)

    def get_keys_qrcodes_batch(
        self, key_public_ids: List[str]
    ) -> List[KeyQrCodeData]:
        unique_ids = list(
            dict.fromkeys(
                pid.strip() for pid in key_public_ids if pid and pid.strip()
            )
        )
        if not unique_ids:
            return []

        keys = self.key_repo.get_qrcodes_by_public_ids(unique_ids)
        keys_by_id = {key.public_id: key for key in keys}

        return [
            self._serialize_key_qrcode(keys_by_id[public_id])
            for public_id in unique_ids
            if public_id in keys_by_id
        ]

    def get_key_only(self, key_public_id: str) -> KeyOnlyData:
        key = self.key_repo.get_only_by_public_id(key_public_id)
        if not key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chave não encontrada.",
            )

        status_obj: Optional[Status] = getattr(key, "status", None)

        return KeyOnlyData(
            public_id=key.public_id,
            identifier_code=key.identifier_code,
            key_number=getattr(key, "key_number", None),
            room_name=key.room_name,
            has_copy=bool(getattr(key, "has_copy", False)),
            notes=getattr(key, "notes", None),
            department_public_id=(
                key.department.public_id if key.department else None
            ),
            block_public_id=key.block.public_id if key.block else None,
            floor_public_id=key.floor.public_id if key.floor else None,
            status_public_id=status_obj.public_id if status_obj else None,
        )

    def create_key(
        self,
        payload: KeyCreatePayload,
        operator: Optional[User] = None,
        ip_address: Optional[str] = None,
    ) -> KeyItemResponse:
        normalized_code = payload.identifier_code.strip().upper()
        existing = self.key_repo.get_by_identifier_code(
            normalized_code, include_deleted=True
        )

        relations = self._resolve_relations(
            department_public_id=payload.department_public_id,
            block_public_id=payload.block_public_id,
            floor_public_id=payload.floor_public_id,
            status_public_id=payload.status_public_id,
        )

        default_status = self.status_repo.get_by_code_and_entity(
            "AVAILABLE", "tb_keys"
        )
        default_status_id = (
            default_status.id if default_status else DEFAULT_AVAILABLE_STATUS_ID
        )
        target_status_id = relations.get("status_id", default_status_id)

        raw_qr = (payload.qr_code or "").strip()
        qr_b64 = (
            raw_qr
            if raw_qr.startswith("data:image/")
            else self._generate_qr_base64(normalized_code)
        )

        if existing:
            is_deleted = (
                existing.status is not None
                and (existing.status.code or "").strip().upper() == "DELETE"
            )
            if not is_deleted:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Já existe uma chave cadastrada com o código '{normalized_code}'.",
                )

            old_snapshot = {
                "identifier_code": existing.identifier_code,
                "room_name": existing.room_name,
                "status_id": existing.status_id,
                "status_code": existing.status.code if existing.status else None,
            }

            try:
                existing.qr_code = qr_b64
                existing.key_number = (
                    payload.key_number.strip() if payload.key_number else None
                )
                existing.room_name = payload.room_name.strip()
                existing.has_copy = bool(payload.has_copy)
                existing.notes = payload.notes.strip() if payload.notes else None
                existing.department_id = relations.get("department_id")
                existing.block_id = relations.get("block_id")
                existing.floor_id = relations.get("floor_id")
                existing.status_id = target_status_id

                if operator:
                    self.audit_repo.create(
                        user_id=operator.id,
                        affected_table="tb_keys",
                        record_id=existing.id,
                        action="UPDATE",
                        old_data=old_snapshot,
                        new_data={
                            "identifier_code": existing.identifier_code,
                            "room_name": existing.room_name,
                            "status_id": existing.status_id,
                        },
                        ip_address=ip_address,
                        notes=f"Reativação da chave deletada {existing.identifier_code}",
                    )

                self.key_repo.commit()
            except Exception:
                self.key_repo.rollback()
                raise

            reactivated = self.key_repo.get_by_public_id(existing.public_id)
            if not reactivated:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Falha ao recuperar chave reativada.",
                )
            return self._serialize_key(reactivated)

        new_key = Key(
            identifier_code=normalized_code,
            qr_code=qr_b64,
            key_number=payload.key_number.strip() if payload.key_number else None,
            room_name=payload.room_name.strip(),
            has_copy=bool(payload.has_copy),
            notes=payload.notes.strip() if payload.notes else None,
            department_id=relations.get("department_id"),
            block_id=relations.get("block_id"),
            floor_id=relations.get("floor_id"),
            status_id=target_status_id,
        )

        try:
            self.key_repo.add(new_key)
            self.key_repo.flush()

            if operator:
                self.audit_repo.create(
                    user_id=operator.id,
                    affected_table="tb_keys",
                    record_id=new_key.id,
                    action="INSERT",
                    old_data=None,
                    new_data={
                        "identifier_code": new_key.identifier_code,
                        "room_name": new_key.room_name,
                    },
                    ip_address=ip_address,
                    notes=f"Cadastro da chave {new_key.identifier_code}",
                )

            self.key_repo.commit()
        except Exception:
            self.key_repo.rollback()
            raise

        created = self.key_repo.get_by_public_id(new_key.public_id)
        if not created:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Falha ao recuperar chave cadastrada.",
            )
        return self._serialize_key(created)

    def update_key(
        self,
        key_public_id: str,
        payload: KeyUpdatePayload,
        operator: Optional[User] = None,
        ip_address: Optional[str] = None,
    ) -> KeyItemResponse:
        key = self.key_repo.get_by_public_id(key_public_id)
        if not key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chave não encontrada.",
            )

        old_snapshot = {
            "identifier_code": key.identifier_code,
            "room_name": key.room_name,
            "status_id": key.status_id,
        }

        if payload.identifier_code is not None:
            normalized_code = payload.identifier_code.strip().upper()
            if normalized_code != key.identifier_code:
                duplicate = self.key_repo.get_by_identifier_code(normalized_code)
                if duplicate and duplicate.id != key.id:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"Já existe outra chave com o código '{normalized_code}'.",
                    )
                key.identifier_code = normalized_code
                key.qr_code = self._generate_qr_base64(normalized_code)

        relations = self._resolve_relations(
            department_public_id=payload.department_public_id,
            block_public_id=payload.block_public_id,
            floor_public_id=payload.floor_public_id,
            status_public_id=payload.status_public_id,
        )

        try:
            if payload.qr_code is not None:
                raw_qr = payload.qr_code.strip()
                key.qr_code = (
                    raw_qr
                    if raw_qr.startswith("data:image/")
                    else self._generate_qr_base64(key.identifier_code)
                )
            elif not (key.qr_code or "").strip().startswith("data:image/"):
                key.qr_code = self._generate_qr_base64(key.identifier_code)

            if payload.key_number is not None:
                key.key_number = payload.key_number.strip() or None
            if payload.room_name is not None:
                key.room_name = payload.room_name.strip()
            if payload.has_copy is not None:
                key.has_copy = bool(payload.has_copy)
            if payload.notes is not None:
                key.notes = payload.notes.strip() or None

            if "department_id" in relations:
                key.department_id = relations["department_id"]
            if "block_id" in relations:
                key.block_id = relations["block_id"]
            if "floor_id" in relations:
                key.floor_id = relations["floor_id"]
            if "status_id" in relations:
                key.status_id = relations["status_id"]

            if operator:
                self.audit_repo.create(
                    user_id=operator.id,
                    affected_table="tb_keys",
                    record_id=key.id,
                    action="UPDATE",
                    old_data=old_snapshot,
                    new_data={
                        "identifier_code": key.identifier_code,
                        "room_name": key.room_name,
                        "status_id": key.status_id,
                    },
                    ip_address=ip_address,
                    notes=f"Atualização da chave {key.identifier_code}",
                )

            self.key_repo.commit()
        except Exception:
            self.key_repo.rollback()
            raise

        updated = self.key_repo.get_by_public_id(key.public_id)
        if not updated:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Falha ao recuperar chave atualizada.",
            )
        return self._serialize_key(updated)

    def delete_key(
        self,
        key_public_id: str,
        operator: Optional[User] = None,
        ip_address: Optional[str] = None,
    ) -> None:
        key = self.key_repo.get_by_public_id(key_public_id)
        if not key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chave não encontrada.",
            )

        open_movements = [
            m
            for m in (getattr(key, "movements", None) or [])
            if getattr(m, "checkin_time", None) is None
        ]
        if open_movements:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Não é possível remover uma chave com retirada em aberto.",
            )

        delete_status = self.status_repo.get_delete_status("tb_keys")
        if not delete_status:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Status 'DELETE' não configurado para tb_keys.",
            )

        old_snapshot = {
            "identifier_code": key.identifier_code,
            "room_name": key.room_name,
            "status_id": key.status_id,
            "status_code": key.status.code if key.status else None,
        }

        try:
            key.status_id = delete_status.id

            if operator:
                self.audit_repo.create(
                    user_id=operator.id,
                    affected_table="tb_keys",
                    record_id=key.id,
                    action="DELETE",
                    old_data=old_snapshot,
                    new_data={
                        "identifier_code": key.identifier_code,
                        "room_name": key.room_name,
                        "status_id": delete_status.id,
                        "status_code": delete_status.code,
                    },
                    ip_address=ip_address,
                    notes=f"Exclusão lógica (soft delete) da chave {key.identifier_code}",
                )

            self.key_repo.commit()
        except Exception:
            self.key_repo.rollback()
            raise
