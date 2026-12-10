import logging
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.repositories.common_repository import CommonRepository
from app.schemas.common_schema import CommonUserOptionResponse
from app.services.user_service import _normalize_text, _only_digits

logger = logging.getLogger(__name__)


class CommonService:
    """Service responsible for orchestrating business logic for keys, blocks, floors, statuses, users, and jobs lookups."""

    def __init__(self, db: Session, repository: Optional[CommonRepository] = None):
        self.db = db
        self.repository = repository or CommonRepository(db)

    def get_blocks_options(self) -> List[Dict[str, Any]]:
        """Fetch blocks from repository returning public_id, nome, and has_floors."""
        blocks = self.repository.get_all_blocks()
        return [
            {
                "public_id": str(b.public_id),
                "nome": b.name,
                "has_floors": bool(getattr(b, "has_floors", True)),
            }
            for b in blocks
        ]

    def get_floors_options(
        self,
        block_public_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Fetch floors from repository returning public_id and nome, optionally filtered by block_public_id."""
        floors = self.repository.get_all_floors(block_public_id=block_public_id)
        return [
            {
                "public_id": str(f.public_id),
                "nome": f.name,
            }
            for f in floors
        ]

    def get_keys_options(self) -> List[Dict[str, Any]]:
        """Fetch keys from repository returning code, nome, bloco, and andar."""
        rows = self.repository.get_all_keys_common()
        return [
            {
                "public_id": str(key_obj.public_id),
                "code": key_obj.identifier_code,
                "nome": key_obj.room_name,
                "bloco": block_name,
                "andar": floor_name,
                "block_public_id": str(block_pub_id) if block_pub_id else None,
                "block_has_floors": (
                    bool(block_has_floors) if block_has_floors is not None else None
                ),
                "floor_public_id": str(floor_pub_id) if floor_pub_id else None,
            }
            for (
                key_obj,
                block_name,
                block_pub_id,
                block_has_floors,
                floor_name,
                floor_pub_id,
            ) in rows
        ]

    def get_statuses_options(
        self,
        entity: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Fetch statuses from repository returning public_id, code, name, and color."""
        statuses = self.repository.get_all_statuses_options(entity=entity)
        return [
            {
                "public_id": str(s.public_id),
                "code": getattr(s, "code", None),
                "name": s.name,
                "color": getattr(s, "color", None),
            }
            for s in statuses
        ]

    def get_jobs_options(
        self,
        search: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Fetch jobs from repository returning public_id and name."""
        jobs = self.repository.get_all_jobs_common(search=search)
        return [
            {
                "public_id": str(j.public_id),
                "name": j.name,
            }
            for j in jobs
        ]

    def list_users_options(
        self,
        search: Optional[str] = None,
        user_type: Optional[str] = None,
    ) -> List[CommonUserOptionResponse]:
        """List registered local users (tb_users) without fetching the full SSO directory."""
        local_users = self.repository.get_all_users_common(
            search=None,
            user_type=user_type,
        )

        options: List[CommonUserOptionResponse] = []

        for u in local_users:
            reg = (u.registration_number or "").strip()
            raw_cpf = u.requester.document_number if u.requester else None
            dept_name = (
                u.requester.department.name
                if u.requester and u.requester.department
                else None
            )
            job_name = (
                u.requester.job.name
                if u.requester and u.requester.job
                else None
            )

            options.append(
                CommonUserOptionResponse(
                    public_id=str(u.public_id),
                    registration_number=reg,
                    nome=u.name,
                    document_number=raw_cpf,
                    user_type=u.user_type,
                    department_name=dept_name,
                    job_name=job_name,
                )
            )

        if search and search.strip():
            term_norm = _normalize_text(search)
            digits_term = _only_digits(search)
            options = [
                opt
                for opt in options
                if term_norm in _normalize_text(opt.nome or "")
                or term_norm in _normalize_text(opt.registration_number or "")
                or term_norm in _normalize_text(opt.department_name or "")
                or term_norm in _normalize_text(opt.job_name or "")
                or (
                    digits_term
                    and digits_term in _only_digits(opt.document_number)
                )
            ]

        options.sort(key=lambda item: _normalize_text(item.nome or ""))
        return options