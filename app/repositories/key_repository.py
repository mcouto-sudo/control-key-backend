from datetime import datetime, time
from typing import Dict, List, Optional, Tuple, Union
from sqlalchemy import asc, case, desc, func, or_
from sqlalchemy.orm import Session, joinedload, load_only

from app.models.key import Key
from app.models.key_movement import KeyMovement
from app.models.location import Block, Department, Floor
from app.models.status import Status
from app.models.user import User
from app.schemas.key_schema import KeysFilterParams


class KeyRepository:
    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _not_deleted_filter():
        return ~Key.status.has(func.upper(func.coalesce(Status.code, "")) == "DELETE")

    def _base_query(self):
        return (
            self.db.query(Key)
            .filter(self._not_deleted_filter())
            .options(
                joinedload(Key.department),
                joinedload(Key.block),
                joinedload(Key.floor),
                joinedload(Key.status),
                joinedload(Key.movements)
                .joinedload(KeyMovement.requester_user)
                .joinedload(User.requester),
            )
        )

    def _table_query(self):
        """Query otimizada para a tabela paginada: não carrega movimentos nem qr_code."""
        return self.db.query(Key).options(
            load_only(
                Key.id,
                Key.public_id,
                Key.identifier_code,
                Key.key_number,
                Key.room_name,
                Key.notes,
                Key.has_copy,
                Key.department_id,
                Key.block_id,
                Key.floor_id,
                Key.status_id,
            ),
            joinedload(Key.department).load_only(Department.id, Department.name),
            joinedload(Key.block).load_only(Block.id, Block.name),
            joinedload(Key.floor).load_only(Floor.id, Floor.name),
            joinedload(Key.status).load_only(
                Status.id, Status.code, Status.name, Status.color
            ),
        )

    @staticmethod
    def _parse_date_start(date_str: Optional[str]) -> Optional[datetime]:
        if not date_str:
            return None
        parsed = datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
        return datetime.combine(parsed, time.min)

    @staticmethod
    def _parse_date_end(date_str: Optional[str]) -> Optional[datetime]:
        if not date_str:
            return None
        parsed = datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
        return datetime.combine(parsed, time.max)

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

    @staticmethod
    def _floor_sort_expressions(direction_fn):
        floor_norm = func.lower(func.coalesce(Floor.name, ""))
        is_terreo = or_(
            floor_norm.like("%terreo%"),
            floor_norm.like("%térreo%"),
        )
        terreo_rank = case((is_terreo, 0), else_=1)
        return [direction_fn(terreo_rank), direction_fn(Floor.name)]

    def get_by_identifier_code(
        self, identifier_code: str, include_deleted: bool = False
    ) -> Optional[Key]:
        code = identifier_code.strip().upper()
        query = (
            self.db.query(Key)
            .options(joinedload(Key.status))
            .filter(Key.identifier_code == code)
        )
        if not include_deleted:
            query = query.filter(self._not_deleted_filter())
        return query.first()

    def get_by_public_id(self, public_id: str) -> Optional[Key]:
        return (
            self._base_query()
            .filter(Key.public_id == public_id.strip())
            .first()
        )

    def get_qrcode_by_public_id(self, public_id: str) -> Optional[Key]:
        """Carrega apenas os campos necessários para a etiqueta e o qr_code."""
        return (
            self.db.query(Key)
            .options(
                load_only(
                    Key.id,
                    Key.public_id,
                    Key.identifier_code,
                    Key.key_number,
                    Key.room_name,
                    Key.qr_code,
                    Key.block_id,
                    Key.floor_id,
                ),
                joinedload(Key.block).load_only(Block.id, Block.name),
                joinedload(Key.floor).load_only(Floor.id, Floor.name),
            )
            .filter(Key.public_id == public_id.strip(), self._not_deleted_filter())
            .first()
        )

    def get_qrcodes_by_public_ids(self, public_ids: List[str]) -> List[Key]:
        """Carrega em lote apenas os campos necessários para as etiquetas e qr_codes."""
        if not public_ids:
            return []

        return (
            self.db.query(Key)
            .options(
                load_only(
                    Key.id,
                    Key.public_id,
                    Key.identifier_code,
                    Key.key_number,
                    Key.room_name,
                    Key.qr_code,
                    Key.block_id,
                    Key.floor_id,
                ),
                joinedload(Key.block).load_only(Block.id, Block.name),
                joinedload(Key.floor).load_only(Floor.id, Floor.name),
            )
            .filter(Key.public_id.in_(public_ids), self._not_deleted_filter())
            .all()
        )

    def get_only_by_public_id(self, public_id: str) -> Optional[Key]:
        """Carrega apenas os dados do formulário de edição (sem qr_code nem movimentos)."""
        return (
            self.db.query(Key)
            .options(
                load_only(
                    Key.id,
                    Key.public_id,
                    Key.identifier_code,
                    Key.key_number,
                    Key.room_name,
                    Key.has_copy,
                    Key.notes,
                    Key.department_id,
                    Key.block_id,
                    Key.floor_id,
                    Key.status_id,
                ),
                joinedload(Key.department).load_only(
                    Department.id, Department.public_id
                ),
                joinedload(Key.block).load_only(Block.id, Block.public_id),
                joinedload(Key.floor).load_only(Floor.id, Floor.public_id),
                joinedload(Key.status).load_only(Status.id, Status.public_id),
            )
            .filter(Key.public_id == public_id.strip(), self._not_deleted_filter())
            .first()
        )

    def get_department_by_public_id(self, public_id: str) -> Optional[Department]:
        return (
            self.db.query(Department)
            .filter(Department.public_id == public_id.strip())
            .first()
        )

    def get_block_by_public_id(self, public_id: str) -> Optional[Block]:
        return (
            self.db.query(Block)
            .filter(Block.public_id == public_id.strip())
            .first()
        )

    def get_floor_by_public_id(self, public_id: str) -> Optional[Floor]:
        return (
            self.db.query(Floor)
            .filter(Floor.public_id == public_id.strip())
            .first()
        )

    def get_stats(self) -> Dict[str, int]:
        rows = (
            self.db.query(
                Status.id,
                func.upper(func.coalesce(Status.code, "")).label("status_code"),
                func.lower(func.coalesce(Status.name, "")).label("status_name"),
                func.count(Key.id).label("count"),
            )
            .outerjoin(Status, Key.status_id == Status.id)
            .filter(or_(Status.code.is_(None), func.upper(Status.code) != "DELETE"))
            .group_by(
                Status.id,
                func.upper(func.coalesce(Status.code, "")),
                func.lower(func.coalesce(Status.name, "")),
            )
            .all()
        )

        total = 0
        available = 0
        checked_out = 0
        maintenance = 0

        for _status_id, status_code, status_name, count in rows:
            qty = int(count or 0)
            total += qty
            code = (status_code or "").strip()
            name = (status_name or "").strip()

            if code in ("AVAILABLE", "DISPONIVEL", "ACTIVE") or name in (
                "available",
                "disponivel",
                "disponível",
                "ativa",
                "ativo",
            ):
                available += qty
            elif code in ("IN_USE", "CHECKED_OUT", "OVERDUE") or name in (
                "checked_out",
                "em_uso",
                "em uso",
                "overdue",
                "em_atraso",
                "em atraso",
            ):
                checked_out += qty
            elif code in ("MAINTENANCE", "LOST", "LOSTED") or name in (
                "maintenance",
                "manutencao",
                "manutenção",
                "lost",
                "losted",
                "perdida",
                "perdido",
            ):
                maintenance += qty

        return {
            "total": total,
            "available": available,
            "checked_out": checked_out,
            "maintenance": maintenance,
        }

    def add(self, instance: Key) -> None:
        self.db.add(instance)

    def flush(self) -> None:
        self.db.flush()

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()

    def _build_order_clauses(
        self,
        sort_by_raw: Optional[str],
        sort_order_raw: Optional[str],
        joins: dict,
    ):
        field = (sort_by_raw or "identifier_code").split(",")[
            0
        ].strip() or "identifier_code"
        order_str = (sort_order_raw or "asc").split(",")[0].strip().lower()
        direction_fn = desc if order_str == "desc" else asc

        direct_sort_map = {
            "id": Key.id,
            "identifier_code": Key.identifier_code,
            "key_number": Key.key_number,
            "room_name": Key.room_name,
            "has_copy": Key.has_copy,
            "created_at": Key.created_at,
            "updated_at": Key.updated_at,
        }

        clauses = []
        if field == "block_name":
            joins["need_block"] = True
            clauses.append(direction_fn(Block.name))
        elif field == "floor_name":
            joins["need_floor"] = True
            clauses.extend(self._floor_sort_expressions(direction_fn))
        elif field == "department_name":
            joins["need_department"] = True
            clauses.append(direction_fn(Department.name))
        elif field in ("status_name", "status"):
            joins["need_status"] = True
            clauses.append(direction_fn(Status.name))
        elif field in direct_sort_map:
            clauses.append(direction_fn(direct_sort_map[field]))
        else:
            clauses.append(direction_fn(Key.identifier_code))

        if field != "id":
            clauses.append(Key.id.asc())

        return clauses

    def search_paginated(self, params: KeysFilterParams) -> Tuple[List[Key], int]:
        """Lista paginada: oculta chaves com status DELETE por padrão, exibindo-as apenas quando o status deletado for explicitamente filtrado."""
        query = self._table_query()

        joined_department = False
        joined_block = False
        joined_floor = False
        joined_status = False

        search_val = self._to_single_value(params.search)
        if search_val:
            term = f"%{search_val}%"
            query = query.filter(
                or_(
                    Key.identifier_code.ilike(term),
                    Key.room_name.ilike(term),
                    Key.key_number.ilike(term),
                )
            )

        identifier_code = self._to_single_value(params.identifier_code)
        if identifier_code:
            query = query.filter(Key.identifier_code.ilike(identifier_code))

        key_number = self._to_single_value(params.key_number)
        if key_number:
            query = query.filter(Key.key_number.ilike(key_number))

        room_name = self._to_single_value(params.room_name)
        if room_name:
            query = query.filter(Key.room_name.ilike(room_name))

        if params.has_copy is not None:
            query = query.filter(Key.has_copy.is_(params.has_copy))

        department_id = self._to_single_value(params.department_public_id)
        if department_id:
            query = query.join(Key.department).filter(
                Department.public_id == department_id
            )
            joined_department = True

        block_id = self._to_single_value(params.block_public_id)
        if block_id:
            query = query.join(Key.block).filter(Block.public_id == block_id)
            joined_block = True

        floor_id = self._to_single_value(params.floor_public_id)
        if floor_id:
            query = query.join(Key.floor).filter(Floor.public_id == floor_id)
            joined_floor = True

        status_val = self._to_single_value(params.status_public_id)
        if status_val:
            query = query.join(Key.status).filter(
                or_(
                    Status.public_id == status_val,
                    func.lower(Status.code) == status_val.lower(),
                    func.lower(Status.name) == status_val.lower(),
                )
            )
            joined_status = True
        else:
            query = query.filter(self._not_deleted_filter())

        start_dt = self._parse_date_start(params.created_at)
        if start_dt:
            query = query.filter(Key.created_at >= start_dt)

        end_dt = self._parse_date_end(params.created_at_end)
        if end_dt:
            query = query.filter(Key.created_at <= end_dt)

        total_items = query.distinct().count()

        joins = {
            "need_block": False,
            "need_floor": False,
            "need_department": False,
            "need_status": False,
        }
        order_clauses = self._build_order_clauses(
            params.sort_by, params.sort_order, joins
        )

        if joins["need_block"] and not joined_block:
            query = query.outerjoin(Key.block)
        if joins["need_floor"] and not joined_floor:
            query = query.outerjoin(Key.floor)
        if joins["need_department"] and not joined_department:
            query = query.outerjoin(Key.department)
        if joins["need_status"] and not joined_status:
            query = query.outerjoin(Key.status)

        query = query.order_by(*order_clauses)

        if not params.all:
            offset = (params.page - 1) * params.page_size
            query = query.offset(offset).limit(params.page_size)

        items = query.all()
        return items, total_items