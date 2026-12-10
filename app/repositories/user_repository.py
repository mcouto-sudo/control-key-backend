from typing import Any, Optional, Tuple
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session, joinedload, load_only

from app.models.key_movement import KeyMovement
from app.models.location import Department
from app.models.status import Status
from app.models.user import Job, Requester, SystemUser, User


class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _not_deleted_filter():
        return ~User.status.has(func.upper(func.coalesce(Status.code, "")) == "DELETE")

    def _base_query(self):
        return (
            self.db.query(User)
            .filter(self._not_deleted_filter())
            .options(
                joinedload(User.status),
                joinedload(User.requester).joinedload(Requester.department),
                joinedload(User.requester).joinedload(Requester.job),
                joinedload(User.system_user),
            )
        )

    def get_by_public_id(self, public_id: str) -> Optional[User]:
        return (
            self._base_query()
            .filter(User.public_id == public_id)
            .first()
        )

    def get_qrcode(self, public_id: str) -> Optional[dict[str, Any]]:
        """Busca apenas os campos necessários para a etiqueta/crachá QR Code do usuário."""
        row = (
            self.db.query(
                User.public_id,
                User.registration_number,
                User.name,
                User.qr_code,
                Job.name.label("job_name"),
                Department.name.label("department_name"),
            )
            .outerjoin(User.requester)
            .outerjoin(Requester.job)
            .outerjoin(Requester.department)
            .filter(
                User.public_id == public_id,
                self._not_deleted_filter(),
            )
            .first()
        )

        if not row:
            return None

        return {
            "public_id": row.public_id,
            "registration_number": row.registration_number,
            "name": row.name,
            "job_name": row.job_name,
            "department_name": row.department_name,
            "qr_code": row.qr_code,
        }

    def get_only(self, public_id: str) -> Optional[dict[str, Any]]:
        """Busca apenas os campos essenciais para preenchimento do formulário de edição (sem qr_code)."""
        row = (
            self.db.query(
                User.public_id,
                User.registration_number,
                User.name,
                User.user_type,
                Status.public_id.label("status_public_id"),
                Job.public_id.label("job_public_id"),
                Department.public_id.label("department_public_id"),
                Requester.document_number,
                Requester.phone,
                SystemUser.email,
                SystemUser.role,
            )
            .outerjoin(User.status)
            .outerjoin(User.requester)
            .outerjoin(Requester.job)
            .outerjoin(Requester.department)
            .outerjoin(User.system_user)
            .filter(
                User.public_id == public_id,
                self._not_deleted_filter(),
            )
            .first()
        )

        if not row:
            return None

        job_public_id = getattr(row, "job_public_id", None) or getattr(
            row, "public_job_id", None
        )
        department_public_id = getattr(
            row, "department_public_id", None
        ) or getattr(row, "public_department_id", None)
        status_public_id = getattr(row, "status_public_id", None) or getattr(
            row, "public_status_id", None
        )

        return {
            "public_id": row.public_id,
            "registration_number": row.registration_number,
            "name": row.name,
            "user_type": row.user_type,
            "status_public_id": status_public_id,
            "job_public_id": job_public_id,
            "department_public_id": department_public_id,
            "document_number": row.document_number,
            "phone": row.phone,
            "email": row.email,
            "role": row.role,
        }

    def get_by_registration_number(self, registration_number: str) -> Optional[User]:
        reg = registration_number.strip()
        if not reg:
            return None
        return (
            self._base_query()
            .filter(User.registration_number == reg)
            .first()
        )

    def list_paginated(
        self,
        page: int = 1,
        page_size: int = 20,
        search: Optional[str] = None,
        user_type: Optional[str] = None,
        department_public_id: Optional[str] = None,
        job_public_id: Optional[str] = None,
    ) -> Tuple[list[User], int]:
        # Carrega apenas os campos necessários para a tabela, omitindo qr_code Base64
        query = (
            self.db.query(User)
            .filter(self._not_deleted_filter())
            .options(
                load_only(
                    User.id,
                    User.public_id,
                    User.registration_number,
                    User.name,
                    User.user_type,
                ),
                joinedload(User.status).load_only(Status.id, Status.name),
                joinedload(User.requester)
                .load_only(
                    Requester.user_id,
                    Requester.document_number,
                    Requester.phone,
                    Requester.department_id,
                    Requester.job_id,
                )
                .joinedload(Requester.department)
                .load_only(Department.id, Department.name),
                joinedload(User.requester)
                .joinedload(Requester.job)
                .load_only(Job.id, Job.name),
                joinedload(User.system_user).load_only(
                    SystemUser.user_id,
                    SystemUser.email,
                    SystemUser.role,
                ),
            )
            .outerjoin(User.requester)
            .outerjoin(Requester.department)
            .outerjoin(Requester.job)
            .outerjoin(User.system_user)
        )

        if user_type in {"system_user", "requester"}:
            query = query.filter(User.user_type == user_type)

        if department_public_id and department_public_id.strip():
            query = query.filter(
                Department.public_id == department_public_id.strip()
            )

        if job_public_id and job_public_id.strip():
            query = query.filter(
                Job.public_id == job_public_id.strip()
            )

        if search and search.strip():
            tokens = [t.strip() for t in search.strip().split() if t.strip()]
            token_filters = []
            for token in tokens:
                term = f"%{token}%"
                digits = "".join(ch for ch in token if ch.isdigit())

                per_token_or = [
                    User.name.ilike(term),
                    User.registration_number.ilike(term),
                    User.public_id.ilike(term),
                    Job.name.ilike(term),
                    Requester.document_number.ilike(term),
                    Requester.phone.ilike(term),
                    Department.name.ilike(term),
                    SystemUser.email.ilike(term),
                ]
                if digits:
                    per_token_or.append(
                        Requester.document_number.ilike(f"%{digits}%")
                    )

                token_filters.append(or_(*per_token_or))

            if token_filters:
                query = query.filter(and_(*token_filters))

        total_items = (
            query.with_entities(func.count(func.distinct(User.id))).scalar() or 0
        )

        safe_page = max(1, page)
        offset = (safe_page - 1) * page_size

        items = (
            query.order_by(User.name.asc(), User.id.desc())
            .offset(offset)
            .limit(page_size)
            .all()
        )
        return items, total_items

    def get_stats(self) -> dict[str, int]:
        total_registered = (
            self.db.query(func.count(User.id))
            .filter(self._not_deleted_filter())
            .scalar()
            or 0
        )

        with_active_keys = (
            self.db.query(
                func.count(func.distinct(KeyMovement.requester_user_id))
            )
            .join(User, User.id == KeyMovement.requester_user_id)
            .filter(
                KeyMovement.checkin_time.is_(None),
                self._not_deleted_filter(),
            )
            .scalar()
            or 0
        )

        without_pending_keys = max(0, total_registered - with_active_keys)

        active_departments = (
            self.db.query(func.count(func.distinct(Requester.department_id)))
            .join(User, User.id == Requester.user_id)
            .filter(
                Requester.department_id.isnot(None),
                self._not_deleted_filter(),
            )
            .scalar()
            or 0
        )

        if active_departments == 0:
            active_departments = (
                self.db.query(func.count(Department.id)).scalar() or 0
            )

        return {
            "total_registered": total_registered,
            "with_active_keys": with_active_keys,
            "without_pending_keys": without_pending_keys,
            "active_departments": active_departments,
        }