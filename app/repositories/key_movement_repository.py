from typing import Dict, List, Optional, Tuple

from sqlalchemy import func, not_, or_
from sqlalchemy.orm import Session, joinedload

from app.models.key import Key
from app.models.key_movement import KeyMovement
from app.models.status import Status
from app.models.user import User

EXCLUDED_BOARD_STATUS_CODES = {"LOST", "LOSTED", "MAINTENANCE", "DELETE"}
EXCLUDED_BOARD_STATUS_NAMES = {"perdida", "manutencao", "manutenção", "deletado"}


class KeyMovementRepository:
    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _not_deleted_movement_filter():
        return ~KeyMovement.status.has(
            func.upper(func.coalesce(Status.code, "")) == "DELETE"
        )

    def _base_query(self):
        return (
            self.db.query(KeyMovement)
            .filter(self._not_deleted_movement_filter())
            .options(
                joinedload(KeyMovement.key).joinedload(Key.block),
                joinedload(KeyMovement.key).joinedload(Key.floor),
                joinedload(KeyMovement.key).joinedload(Key.department),
                joinedload(KeyMovement.requester_user).joinedload(User.requester),
                joinedload(KeyMovement.operator_user),
                joinedload(KeyMovement.return_user).joinedload(User.requester),
                joinedload(KeyMovement.return_operator_user),
                joinedload(KeyMovement.status),
            )
        )

    def get_open_movement_by_key_id(self, key_id: int) -> Optional[KeyMovement]:
        return (
            self.db.query(KeyMovement)
            .options(
                joinedload(KeyMovement.requester_user).joinedload(User.requester),
                joinedload(KeyMovement.status),
            )
            .filter(
                KeyMovement.key_id == key_id,
                KeyMovement.checkin_time.is_(None),
                self._not_deleted_movement_filter(),
            )
            .order_by(KeyMovement.checkout_time.desc())
            .first()
        )

    def get_by_public_id(self, public_id: str) -> Optional[KeyMovement]:
        return (
            self._base_query()
            .filter(KeyMovement.public_id == public_id)
            .first()
        )

    def list_paginated(
        self, page: int = 1, page_size: int = 20
    ) -> Tuple[List[KeyMovement], int]:
        safe_page = max(1, page)
        safe_page_size = max(1, page_size)

        query = self._base_query().order_by(KeyMovement.checkout_time.desc())
        total_items = query.distinct().count()
        items = (
            query.offset((safe_page - 1) * safe_page_size)
            .limit(safe_page_size)
            .all()
        )
        return items, total_items

    def get_pickup_counts_by_key_id(self) -> Dict[int, int]:
        rows = (
            self.db.query(
                KeyMovement.key_id,
                func.count(KeyMovement.id).label("pickup_count"),
            )
            .outerjoin(Status, KeyMovement.status_id == Status.id)
            .filter(
                func.coalesce(func.upper(Status.code), "") != "CANCELLED",
                func.coalesce(func.upper(Status.code), "") != "CANCELED",
                func.coalesce(func.upper(Status.code), "") != "CANCELADO",
                func.coalesce(func.upper(Status.code), "") != "DELETE",
                func.coalesce(func.lower(Status.name), "") != "cancelado",
                func.coalesce(func.lower(Status.name), "") != "cancelled",
                func.coalesce(func.lower(Status.name), "") != "deletado",
            )
            .group_by(KeyMovement.key_id)
            .all()
        )
        return {
            int(row.key_id): int(row.pickup_count or 0)
            for row in rows
            if row.key_id is not None
        }

    def list_keys_for_board(self) -> List[Key]:
        return (
            self.db.query(Key)
            .outerjoin(Status, Key.status_id == Status.id)
            .options(
                joinedload(Key.block),
                joinedload(Key.floor),
                joinedload(Key.department),
                joinedload(Key.status),
                joinedload(Key.movements).joinedload(KeyMovement.requester_user),
                joinedload(Key.movements).joinedload(KeyMovement.status),
            )
            .filter(
                not_(
                    or_(
                        func.upper(func.coalesce(Status.code, "")).in_(
                            EXCLUDED_BOARD_STATUS_CODES
                        ),
                        func.lower(func.coalesce(Status.name, "")).in_(
                            EXCLUDED_BOARD_STATUS_NAMES
                        ),
                    )
                )
            )
            .all()
        )