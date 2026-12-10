from typing import List, Optional, Tuple
from sqlalchemy import asc, desc, func, or_
from sqlalchemy.orm import Session

from app.models.status import Status


class StatusRepository:
    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _not_deleted_filter():
        return func.upper(func.coalesce(Status.code, "")) != "DELETE"

    def get_by_id(self, status_id: int) -> Optional[Status]:
        return self.db.query(Status).filter(Status.id == status_id).first()

    def get_by_public_id(self, public_id: str) -> Optional[Status]:
        return (
            self.db.query(Status)
            .filter(Status.public_id == public_id.strip())
            .first()
        )

    def get_active_by_public_id(
        self, public_id: str, entity: Optional[str] = None
    ) -> Optional[Status]:
        """Busca um status pelo public_id garantindo que não esteja marcado como DELETE."""
        query = self.db.query(Status).filter(
            Status.public_id == public_id.strip(),
            self._not_deleted_filter(),
        )
        if entity and entity.strip():
            query = query.filter(
                func.lower(func.coalesce(Status.entity, ""))
                == entity.strip().lower()
            )
        return query.first()

    def get_by_name_and_entity(self, name: str, entity: str) -> Optional[Status]:
        return (
            self.db.query(Status)
            .filter(
                func.lower(Status.name) == name.strip().lower(),
                func.lower(Status.entity) == entity.strip().lower(),
            )
            .first()
        )

    def get_by_code_and_entity(self, code: str, entity: str) -> Optional[Status]:
        return (
            self.db.query(Status)
            .filter(
                func.upper(Status.code) == code.strip().upper(),
                func.lower(Status.entity) == entity.strip().lower(),
            )
            .first()
        )

    def get_first_by_codes_or_names(
        self,
        entity: str,
        codes: List[str],
        names: List[str],
    ) -> Optional[Status]:
        """Busca o primeiro status ativo da entidade que corresponda a qualquer código ou nome informado."""
        upper_codes = [c.strip().upper() for c in codes if c and c.strip()]
        lower_names = [n.strip().lower() for n in names if n and n.strip()]

        return (
            self.db.query(Status)
            .filter(
                func.lower(func.coalesce(Status.entity, "")) == entity.strip().lower(),
                self._not_deleted_filter(),
                or_(
                    func.upper(func.coalesce(Status.code, "")).in_(upper_codes),
                    func.lower(func.coalesce(Status.name, "")).in_(lower_names),
                ),
            )
            .first()
        )

    def get_delete_status(self, entity: str = "tb_keys") -> Optional[Status]:
        """Busca o status DELETE específico da entidade (ex: 'tb_keys')."""
        return self.get_by_code_and_entity("DELETE", entity)

    def list_by_entity(
        self,
        entity: str,
        include_deleted: bool = False,
        search: Optional[str] = None,
    ) -> List[Status]:
        query = self.db.query(Status).filter(
            func.lower(Status.entity) == entity.strip().lower()
        )

        if not include_deleted:
            query = query.filter(self._not_deleted_filter())

        if search and search.strip():
            term = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    Status.code.ilike(term),
                    Status.name.ilike(term),
                    Status.description.ilike(term),
                )
            )

        return query.order_by(asc(Status.id)).all()

    def list_all(
        self,
        entity: Optional[str] = None,
        include_deleted: bool = False,
        search: Optional[str] = None,
    ) -> List[Status]:
        query = self.db.query(Status)

        if entity and entity.strip():
            query = query.filter(
                func.lower(Status.entity) == entity.strip().lower()
            )

        if not include_deleted:
            query = query.filter(self._not_deleted_filter())

        if search and search.strip():
            term = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    Status.code.ilike(term),
                    Status.name.ilike(term),
                    Status.description.ilike(term),
                )
            )

        return query.order_by(asc(Status.id)).all()

    def search_paginated(
        self,
        page: int = 1,
        page_size: int = 20,
        entity: Optional[str] = None,
        search: Optional[str] = None,
        include_deleted: bool = False,
        sort_by: str = "id",
        sort_order: str = "asc",
    ) -> Tuple[List[Status], int]:
        query = self.db.query(Status)

        if entity and entity.strip():
            query = query.filter(
                func.lower(Status.entity) == entity.strip().lower()
            )

        if not include_deleted:
            query = query.filter(self._not_deleted_filter())

        if search and search.strip():
            term = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    Status.code.ilike(term),
                    Status.name.ilike(term),
                    Status.description.ilike(term),
                )
            )

        total_items = query.count()

        direction_fn = desc if (sort_order or "").strip().lower() == "desc" else asc
        allowed_sort = {
            "id": Status.id,
            "code": Status.code,
            "name": Status.name,
            "entity": Status.entity,
            "color": Status.color,
        }
        sort_col = allowed_sort.get((sort_by or "id").strip(), Status.id)
        query = query.order_by(direction_fn(sort_col), asc(Status.id))

        offset = max(0, (max(1, page) - 1) * max(1, page_size))
        items = query.offset(offset).limit(max(1, page_size)).all()

        return items, total_items

    def add(self, instance: Status) -> None:
        self.db.add(instance)

    def flush(self) -> None:
        self.db.flush()

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()