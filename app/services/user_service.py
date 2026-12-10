import base64
from datetime import datetime
import io
import json
import logging
import math
from pathlib import Path
import secrets
import time
import unicodedata
from typing import Any, Optional
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
import httpx
import qrcode
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.location import Department
from app.models.status import Status
from app.models.user import Job, Requester, SystemUser, User
from app.repositories.user_repository import UserRepository
from app.schemas.base_schema import PaginationMeta
from app.schemas.user_schema import (
    UserCreatePayload,
    UserItemResponse,
    UserOnlyData,
    UserPaginatedResponse,
    UserQrCodeData,
    UserTableItemResponse,
    UserUpdatePayload,
)

logger = logging.getLogger(__name__)

SAO_PAULO_TZ = ZoneInfo("America/Sao_Paulo")
SSO_CACHE_DIR = Path(__file__).resolve().parent.parent.parent / "storage" / "sso"
SSO_USER_DETAIL_CACHE_TTL = 3600

CPF_SSO_FIELDS = (
    "cpf",
    "numcpf",
    "document_number",
    "cpf_cnpj",
    "cpf_number",
    "documento",
    "employee_id",
)


def _only_digits(value: Any) -> str:
    if value is None:
        return ""
    return "".join(ch for ch in str(value) if ch.isdigit())


def _generate_qr_code_base64(
    document_number: Optional[str],
    registration_number: Optional[str],
) -> Optional[str]:
    cpf_digits = _only_digits(document_number)
    payload = (
        cpf_digits
        if len(cpf_digits) == 11
        else (registration_number or "").strip()
    )
    if not payload:
        return None

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(payload)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("utf-8")
    return f"data:image/png;base64,{encoded}"


def _extract_sso_cpf(data: dict[str, Any]) -> str:
    for field in CPF_SSO_FIELDS:
        val = data.get(field)
        if val is not None:
            digits = _only_digits(val)
            if len(digits) == 11:
                return digits
    return ""


def _generate_hef_token(instant: datetime | None = None) -> str:
    dt = (instant or datetime.now(SAO_PAULO_TZ)).astimezone(SAO_PAULO_TZ)
    return str((dt.year * dt.minute * dt.hour) // dt.month)


def _normalize_text(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    no_accents = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return no_accents.upper().strip()


def _read_sso_details_cache() -> dict[str, Any]:
    details_cache_file = SSO_CACHE_DIR / "sso_user_details.json"
    if not details_cache_file.is_file():
        return {}
    try:
        loaded = json.loads(details_cache_file.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else {}
    except Exception:
        return {}


def _write_sso_details_cache(cache_map: dict[str, Any]) -> None:
    try:
        SSO_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        details_cache_file = SSO_CACHE_DIR / "sso_user_details.json"
        details_cache_file.write_text(
            json.dumps(cache_map, ensure_ascii=False),
            encoding="utf-8",
        )
    except Exception:
        pass


def _is_valid_sso_user_payload(user_obj: Any) -> bool:
    if not isinstance(user_obj, dict):
        return False
    return bool(
        user_obj.get("display_name")
        or user_obj.get("name")
        or user_obj.get("numcad")
        or user_obj.get("matricula")
        or user_obj.get("registration_number")
        or user_obj.get("sam_account_name")
        or _extract_sso_cpf(user_obj)
    )


def _fetch_sso_single_user(
    identifier: str, force_refresh: bool = False
) -> dict[str, Any] | None:
    clean_id = (identifier or "").strip()
    if not clean_id or not settings.SSO_GATEWAY_URL:
        return None

    cache_key = clean_id.lower()
    cache_map = _read_sso_details_cache()

    if not force_refresh and cache_map:
        entry = cache_map.get(cache_key)
        if (
            isinstance(entry, dict)
            and (time.time() - float(entry.get("cached_at", 0)))
            < SSO_USER_DETAIL_CACHE_TTL
            and _is_valid_sso_user_payload(entry.get("user"))
        ):
            return entry["user"]

    base_url = f"{settings.SSO_GATEWAY_URL.rstrip('/')}/api/session.php"
    verify: bool | str = settings.SSO_CA_BUNDLE if settings.SSO_CA_BUNDLE else True

    for attempt in range(2):
        token = _generate_hef_token()
        url = f"{base_url}?e={clean_id}&token={token}"
        try:
            with httpx.Client(
                timeout=httpx.Timeout(10.0, connect=5.0),
                follow_redirects=False,
                verify=verify,
            ) as client:
                resp = client.get(url, headers={"Accept": "application/json"})
        except httpx.HTTPError as exc:
            logger.error("[sso] HTTP error fetching single user %s: %s", clean_id, exc)
            return None

        if resp.status_code == 403 and attempt == 0:
            time.sleep(1)
            continue

        if resp.status_code == 200:
            try:
                payload = resp.json()
            except ValueError:
                return None

            user_obj = (
                payload.get("user")
                if isinstance(payload, dict) and isinstance(payload.get("user"), dict)
                else payload
                if isinstance(payload, dict)
                else None
            )

            if _is_valid_sso_user_payload(user_obj):
                assert isinstance(user_obj, dict)
                cache_map[cache_key] = {
                    "cached_at": time.time(),
                    "user": user_obj,
                }
                _write_sso_details_cache(cache_map)
                return user_obj

        return None

    return None


def _extract_registration_from_sso(
    sso_data: dict[str, Any], fallback_reg: str = ""
) -> str:
    for field in ("numcad", "matricula", "registration_number", "chapa"):
        val = sso_data.get(field)
        if val is not None and str(val).strip() and str(val).strip().lower() != "null":
            return str(val).strip()[:20]
    return fallback_reg.strip()[:20]


def _extract_employees_list(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [u for u in payload if isinstance(u, dict)]
    if isinstance(payload, dict):
        for key in ("users", "funcionarios", "employees", "items", "data"):
            val = payload.get(key)
            if isinstance(val, list):
                return [u for u in val if isinstance(u, dict)]
            if isinstance(val, dict):
                for inner_key in ("users", "funcionarios", "employees", "items"):
                    inner = val.get(inner_key)
                    if isinstance(inner, list):
                        return [u for u in inner if isinstance(inner, dict)]
    return []


def _fetch_sso_employees_list() -> list[dict[str, Any]]:
    if not settings.SSO_GATEWAY_URL:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="SSO_GATEWAY_URL não configurado.",
        )

    base_url = f"{settings.SSO_GATEWAY_URL.rstrip('/')}/api/session.php"
    verify: bool | str = settings.SSO_CA_BUNDLE if settings.SSO_CA_BUNDLE else True

    for attempt in range(2):
        token = _generate_hef_token()
        url = f"{base_url}?funcionarios&token={token}"
        try:
            with httpx.Client(
                timeout=httpx.Timeout(30.0, connect=5.0),
                follow_redirects=False,
                verify=verify,
            ) as client:
                resp = client.get(url, headers={"Accept": "application/json"})
        except httpx.HTTPError as exc:
            logger.error("[sso] HTTP error fetching all employees: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Falha ao consultar funcionários no SSO: {exc}",
            ) from exc

        if resp.status_code == 403 and attempt == 0:
            time.sleep(1)
            continue

        if resp.status_code == 200:
            try:
                payload = resp.json()
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Resposta JSON inválida do gateway SSO.",
                ) from exc

            return _extract_employees_list(payload)

    raise HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail="Gateway SSO não retornou a lista de funcionários.",
    )


class UserService:
    def __init__(self, db: Session):
        self.db = db
        self.user_repo = UserRepository(db)

    def _save_and_refresh(self, user: User) -> User:
        self.db.commit()
        self.db.refresh(user)
        return self.user_repo.get_by_public_id(user.public_id) or user

    def _resolve_department(
        self, department_public_id: Optional[str]
    ) -> Optional[Department]:
        if not department_public_id:
            return None
        dept = (
            self.db.query(Department)
            .filter(Department.public_id == department_public_id)
            .first()
        )
        if not dept:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Departamento não encontrado.",
            )
        return dept

    def _resolve_job(self, job_public_id: Optional[str]) -> Optional[Job]:
        if not job_public_id:
            return None
        job = (
            self.db.query(Job)
            .filter(Job.public_id == job_public_id)
            .first()
        )
        if not job:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Cargo não encontrado.",
            )
        return job

    def _get_or_create_job_by_name(
        self,
        job_title: Optional[str],
        jobs_cache: Optional[dict[str, Job]] = None,
    ) -> Optional[Job]:
        clean_title = (job_title or "").strip()[:50]
        if not clean_title:
            return None

        norm_key = _normalize_text(clean_title)
        if jobs_cache is not None and norm_key in jobs_cache:
            return jobs_cache[norm_key]

        existing = (
            self.db.query(Job)
            .filter(func.lower(Job.name) == clean_title.lower())
            .first()
        )
        if existing:
            if jobs_cache is not None:
                jobs_cache[norm_key] = existing
            return existing

        new_job = Job(name=clean_title)
        self.db.add(new_job)
        self.db.flush()
        if jobs_cache is not None:
            jobs_cache[norm_key] = new_job
        return new_job

    def _match_department_from_office(
        self, office: Optional[str], departments: Optional[list[Department]] = None
    ) -> Optional[Department]:
        if not office or not office.strip():
            return None
        office_norm = _normalize_text(office)
        dept_list = (
            departments if departments is not None else self.db.query(Department).all()
        )
        for dept in dept_list:
            dept_norm = _normalize_text(dept.name or "")
            if dept_norm and (dept_norm in office_norm or office_norm in dept_norm):
                return dept
        return None

    def _resolve_status_id(self, status_public_id: Optional[str]) -> int:
        if status_public_id and status_public_id.strip():
            st = (
                self.db.query(Status)
                .filter(Status.public_id == status_public_id.strip())
                .first()
            )
            if not st:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Status informado não encontrado.",
                )
            return st.id

        active_status = (
            self.db.query(Status)
            .filter(
                func.lower(func.coalesce(Status.entity, "")) == "tb_users",
                or_(
                    func.upper(func.coalesce(Status.code, "")) == "ACTIVE",
                    func.lower(func.coalesce(Status.name, "")).in_(["ativo", "active"]),
                ),
            )
            .first()
        )
        if active_status:
            return active_status.id

        fallback = (
            self.db.query(Status)
            .filter(
                or_(
                    func.upper(func.coalesce(Status.code, "")) == "ACTIVE",
                    func.lower(func.coalesce(Status.name, "")).in_(["ativo", "active"]),
                )
            )
            .first()
        )
        return fallback.id if fallback else 1

    def _to_table_item(self, user: User) -> UserTableItemResponse:
        status_obj = getattr(user, "status", None)
        req = getattr(user, "requester", None)
        sys_u = getattr(user, "system_user", None)
        job = getattr(req, "job", None) if req else None
        dept = getattr(req, "department", None) if req else None

        return UserTableItemResponse(
            public_id=user.public_id,
            registration_number=user.registration_number,
            name=user.name,
            user_type=user.user_type,
            status_name=getattr(status_obj, "name", None),
            job_name=getattr(job, "name", None),
            department_name=getattr(dept, "name", None),
            document_number=getattr(req, "document_number", None),
            phone=getattr(req, "phone", None),
            email=getattr(sys_u, "email", None),
            role=getattr(sys_u, "role", None),
        )

    def _to_response(self, user: User) -> UserItemResponse:
        status_obj = getattr(user, "status", None)
        req = getattr(user, "requester", None)
        sys_u = getattr(user, "system_user", None)
        job = getattr(req, "job", None) if req else None
        dept = getattr(req, "department", None) if req else None
        doc_number = getattr(req, "document_number", None)

        if not user.qr_code:
            generated_qr = _generate_qr_code_base64(
                document_number=doc_number,
                registration_number=user.registration_number,
            )
            if generated_qr:
                user.qr_code = generated_qr
                self.db.commit()
                self.db.refresh(user)

        return UserItemResponse(
            public_id=user.public_id,
            registration_number=user.registration_number,
            name=user.name,
            user_type=user.user_type,
            status_public_id=getattr(status_obj, "public_id", None),
            status_name=getattr(status_obj, "name", None),
            job_public_id=getattr(job, "public_id", None),
            job_name=getattr(job, "name", None),
            department_public_id=getattr(dept, "public_id", None),
            department_name=getattr(dept, "name", None),
            document_number=doc_number,
            phone=getattr(req, "phone", None),
            email=getattr(sys_u, "email", None),
            role=getattr(sys_u, "role", None),
            qr_code=user.qr_code,
            last_login=getattr(sys_u, "last_login", None),
            created_at=user.created_at,
        )

    def get_user_stats(self) -> dict[str, int]:
        return self.user_repo.get_stats()

    def list_users(
        self,
        page: int = 1,
        page_size: int = 20,
        search: Optional[str] = None,
        user_type: Optional[str] = None,
        department_public_id: Optional[str] = None,
        job_public_id: Optional[str] = None,
    ) -> UserPaginatedResponse:
        items, total_items = self.user_repo.list_paginated(
            page=page,
            page_size=page_size,
            search=search,
            user_type=user_type,
            department_public_id=department_public_id,
            job_public_id=job_public_id,
        )
        total_pages = max(1, math.ceil(total_items / page_size)) if total_items else 1
        safe_page = min(max(1, page), total_pages)
        has_previous = safe_page > 1
        has_next = safe_page < total_pages

        return UserPaginatedResponse(
            items=[self._to_table_item(u) for u in items],
            pagination=PaginationMeta(
                page=safe_page,
                page_size=page_size,
                total_items=total_items,
                total_records=total_items,
                total_pages=total_pages,
                has_next=has_next,
                has_previous=has_previous,
            ),
        )

    def get_user_qrcode(self, user_public_id: str) -> UserQrCodeData:
        qr_data = self.user_repo.get_qrcode(user_public_id)
        if not qr_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário não encontrado.",
            )

        if not qr_data.get("qr_code"):
            user = self.user_repo.get_by_public_id(user_public_id)
            if user:
                doc_number = getattr(getattr(user, "requester", None), "document_number", None)
                generated_qr = _generate_qr_code_base64(
                    document_number=doc_number,
                    registration_number=user.registration_number,
                )
                if generated_qr:
                    user.qr_code = generated_qr
                    self.db.commit()
                    qr_data["qr_code"] = generated_qr

        return UserQrCodeData(**qr_data)

    def get_user_only(self, user_public_id: str) -> UserOnlyData:
        only_data = self.user_repo.get_only(user_public_id)
        if not only_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário não encontrado.",
            )
        return UserOnlyData(**only_data)

    def get_user_by_public_id(self, user_public_id: str) -> UserItemResponse:
        user = self.user_repo.get_by_public_id(user_public_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário não encontrado.",
            )
        return self._to_response(user)

    def find_or_provision_by_registration(
        self, registration_number: str
    ) -> UserItemResponse:
        reg = registration_number.strip()
        if not reg:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Matrícula inválida.",
            )

        existing = self.user_repo.get_by_registration_number(reg)
        if existing:
            return self._to_response(existing)

        sso_data = _fetch_sso_single_user(reg)
        if not sso_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário não encontrado no banco local nem no gateway SSO.",
            )

        cpf_digits = _extract_sso_cpf(sso_data) or None
        resolved_status_id = self._resolve_status_id(None)
        resolved_reg = _extract_registration_from_sso(sso_data, fallback_reg=reg)
        display_name = str(
            sso_data.get("display_name") or sso_data.get("name") or resolved_reg
        ).strip()[:100]
        matched_job = self._get_or_create_job_by_name(sso_data.get("title"))
        matched_dept = self._match_department_from_office(sso_data.get("office"))

        new_user = User(
            registration_number=resolved_reg,
            name=display_name,
            user_type="requester",
            qr_code=_generate_qr_code_base64(cpf_digits, resolved_reg),
            status_id=resolved_status_id,
        )
        self.db.add(new_user)
        self.db.flush()

        requester = Requester(
            user_id=new_user.id,
            job_id=matched_job.id if matched_job else None,
            department_id=matched_dept.id if matched_dept else None,
            document_number=cpf_digits[:20] if cpf_digits else None,
        )
        self.db.add(requester)

        saved_user = self._save_and_refresh(new_user)
        return self._to_response(saved_user)

    def find_or_provision_by_cpf(self, cpf: str) -> UserItemResponse:
        cpf_digits = _only_digits(cpf)
        if len(cpf_digits) != 11:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="CPF inválido.",
            )

        existing_req = (
            self.db.query(Requester)
            .filter(Requester.document_number == cpf_digits)
            .first()
        )
        if existing_req and existing_req.user:
            full_user = self.user_repo.get_by_public_id(existing_req.user.public_id)
            if full_user:
                return self._to_response(full_user)

        sso_data = _fetch_sso_single_user(cpf_digits)
        if not sso_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Colaborador não encontrado no SSO para o CPF informado.",
            )

        matched_reg = _extract_registration_from_sso(sso_data)
        if matched_reg:
            existing_by_reg = self.user_repo.get_by_registration_number(matched_reg)
            if existing_by_reg:
                if (
                    existing_by_reg.requester
                    and not existing_by_reg.requester.document_number
                ):
                    existing_by_reg.requester.document_number = cpf_digits
                    existing_by_reg.qr_code = _generate_qr_code_base64(
                        cpf_digits, existing_by_reg.registration_number
                    )
                    saved = self._save_and_refresh(existing_by_reg)
                    return self._to_response(saved)
                return self._to_response(existing_by_reg)

        resolved_status_id = self._resolve_status_id(None)
        reg_to_save = (matched_reg or cpf_digits)[:20]
        display_name = str(
            sso_data.get("display_name") or sso_data.get("name") or reg_to_save
        ).strip()[:100]
        matched_job = self._get_or_create_job_by_name(sso_data.get("title"))
        matched_dept = self._match_department_from_office(sso_data.get("office"))

        new_user = User(
            registration_number=reg_to_save,
            name=display_name,
            user_type="requester",
            qr_code=_generate_qr_code_base64(cpf_digits, reg_to_save),
            status_id=resolved_status_id,
        )
        self.db.add(new_user)
        self.db.flush()

        requester = Requester(
            user_id=new_user.id,
            job_id=matched_job.id if matched_job else None,
            department_id=matched_dept.id if matched_dept else None,
            document_number=cpf_digits,
        )
        self.db.add(requester)

        saved_user = self._save_and_refresh(new_user)
        return self._to_response(saved_user)

    def sync_all_from_sso(self) -> dict[str, int]:
        sso_employees = _fetch_sso_employees_list()
        if not sso_employees:
            return {"created": 0, "updated": 0, "skipped": 0, "total_sso": 0}

        all_db_users = self.db.query(User).all()
        existing_regs: set[str] = set()
        existing_by_name: dict[str, User] = {}

        for u in all_db_users:
            if u.registration_number:
                existing_regs.add(u.registration_number.strip())
            if u.name:
                existing_by_name[_normalize_text(u.name)] = u

        existing_cpfs = {
            _only_digits(doc)
            for (doc,) in self.db.query(Requester.document_number).all()
            if doc and _only_digits(doc)
        }

        resolved_status_id = self._resolve_status_id(None)
        departments = self.db.query(Department).all()
        jobs_cache: dict[str, Job] = {
            _normalize_text(j.name): j
            for j in self.db.query(Job).all()
            if j.name
        }

        created_count = 0
        updated_count = 0
        skipped_count = 0

        for item in sso_employees:
            login = str(
                item.get("login") or item.get("sam_account_name") or ""
            ).strip()

            raw_reg = _extract_registration_from_sso(item, fallback_reg="")
            cpf_digits = _extract_sso_cpf(item) or ""
            enriched = dict(item)

            if (not raw_reg or not raw_reg.isdigit() or not cpf_digits) and login:
                detail = _fetch_sso_single_user(login, force_refresh=False)
                if isinstance(detail, dict):
                    for k, v in detail.items():
                        if v is not None and (
                            enriched.get(k) is None
                            or str(enriched.get(k)).strip() == ""
                        ):
                            enriched[k] = v
                    raw_reg = _extract_registration_from_sso(
                        enriched, fallback_reg=""
                    )
                    cpf_digits = _extract_sso_cpf(enriched) or ""

            if not raw_reg or not raw_reg.isdigit():
                skipped_count += 1
                continue

            reg = raw_reg[:20]
            display_name = str(
                enriched.get("display_name") or enriched.get("name") or reg
            ).strip()[:100]
            name_key = _normalize_text(display_name)
            matched_job = self._get_or_create_job_by_name(
                enriched.get("title"), jobs_cache=jobs_cache
            )
            matched_dept = self._match_department_from_office(
                enriched.get("office"), departments=departments
            )

            existing_user = existing_by_name.get(name_key)
            if existing_user:
                changed = False
                if (
                    existing_user.registration_number != reg
                    and reg not in existing_regs
                ):
                    existing_regs.discard(existing_user.registration_number)
                    existing_user.registration_number = reg
                    existing_regs.add(reg)
                    changed = True

                if existing_user.requester:
                    if (
                        cpf_digits
                        and not existing_user.requester.document_number
                        and cpf_digits not in existing_cpfs
                    ):
                        existing_user.requester.document_number = cpf_digits[:20]
                        existing_cpfs.add(cpf_digits)
                        changed = True
                    if matched_job and not existing_user.requester.job_id:
                        existing_user.requester.job_id = matched_job.id
                        changed = True
                    if matched_dept and not existing_user.requester.department_id:
                        existing_user.requester.department_id = matched_dept.id
                        changed = True

                if changed:
                    existing_user.qr_code = _generate_qr_code_base64(
                        cpf_digits
                        or getattr(
                            existing_user.requester, "document_number", None
                        ),
                        existing_user.registration_number,
                    )
                    updated_count += 1
                else:
                    skipped_count += 1
                continue

            if reg in existing_regs or (
                cpf_digits and cpf_digits in existing_cpfs
            ):
                skipped_count += 1
                continue

            new_user = User(
                registration_number=reg,
                name=display_name,
                user_type="requester",
                qr_code=_generate_qr_code_base64(cpf_digits or None, reg),
                status_id=resolved_status_id,
            )
            self.db.add(new_user)
            self.db.flush()

            requester = Requester(
                user_id=new_user.id,
                job_id=matched_job.id if matched_job else None,
                department_id=matched_dept.id if matched_dept else None,
                document_number=cpf_digits[:20] if cpf_digits else None,
            )
            self.db.add(requester)

            existing_regs.add(reg)
            existing_by_name[name_key] = new_user
            if cpf_digits:
                existing_cpfs.add(cpf_digits)
            created_count += 1

        if created_count > 0 or updated_count > 0:
            self.db.commit()

        logger.info(
            "[sync_all_from_sso] total_sso=%s created=%s updated=%s skipped=%s",
            len(sso_employees),
            created_count,
            updated_count,
            skipped_count,
        )

        return {
            "created": created_count,
            "updated": updated_count,
            "skipped": skipped_count,
            "total_sso": len(sso_employees),
        }

    def create_requester_for_checkout(
        self,
        registration_number: Optional[str],
        name: str,
        department_public_id: Optional[str] = None,
        job_public_id: Optional[str] = None,
        document_number: Optional[str] = None,
        phone: Optional[str] = None,
        status_public_id: Optional[str] = None,
    ) -> UserItemResponse:
        payload = UserCreatePayload(
            registration_number=registration_number,
            name=name,
            user_type="requester",
            status_public_id=status_public_id,
            requester={
                "job_public_id": job_public_id,
                "department_public_id": department_public_id,
                "document_number": document_number,
                "phone": phone,
            },
        )
        return self.create_user(payload)

    def create_user(self, payload: UserCreatePayload) -> UserItemResponse:
        raw_reg = (payload.registration_number or "").strip()
        cpf_digits = (
            _only_digits(payload.requester.document_number)
            if payload.requester and payload.requester.document_number
            else ""
        )

        if raw_reg:
            reg = raw_reg[:20]
        elif cpf_digits:
            reg = cpf_digits[:20]
        else:
            reg = f"EXT-{secrets.token_hex(4).upper()}"

        existing = self.user_repo.get_by_registration_number(reg)
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Já existe um usuário com essa matrícula ou CPF.",
            )

        if cpf_digits:
            existing_cpf = (
                self.db.query(Requester)
                .filter(Requester.document_number == cpf_digits)
                .first()
            )
            if existing_cpf:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Já existe um colaborador cadastrado com esse CPF.",
                )

        resolved_status_id = self._resolve_status_id(payload.status_public_id)

        user = User(
            registration_number=reg,
            name=payload.name.strip(),
            user_type=payload.user_type,
            qr_code=_generate_qr_code_base64(cpf_digits, reg),
            status_id=resolved_status_id,
        )
        self.db.add(user)
        self.db.flush()

        if payload.user_type == "requester":
            job = self._resolve_job(
                payload.requester.job_public_id if payload.requester else None
            )
            dept = self._resolve_department(
                payload.requester.department_public_id if payload.requester else None
            )
            requester = Requester(
                user_id=user.id,
                job_id=job.id if job else None,
                department_id=dept.id if dept else None,
                document_number=cpf_digits[:20] if cpf_digits else None,
                phone=payload.requester.phone if payload.requester else None,
            )
            self.db.add(requester)
        elif payload.user_type == "system_user":
            if not payload.system_user or not payload.system_user.email.strip():
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="E-mail é obrigatório para usuários do sistema.",
                )
            existing_email = (
                self.db.query(SystemUser)
                .filter(SystemUser.email == payload.system_user.email.strip())
                .first()
            )
            if existing_email:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Já existe um usuário do sistema com esse e-mail.",
                )
            sys_user = SystemUser(
                user_id=user.id,
                email=payload.system_user.email.strip(),
                password_hash=secrets.token_hex(32),
                role=payload.system_user.role,
            )
            self.db.add(sys_user)

        saved_user = self._save_and_refresh(user)
        return self._to_response(saved_user)

    def update_user(
        self, user_public_id: str, payload: UserUpdatePayload
    ) -> UserItemResponse:
        user = self.user_repo.get_by_public_id(user_public_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário não encontrado.",
            )

        if payload.registration_number is not None:
            raw_reg = payload.registration_number.strip()
            if raw_reg:
                conflict = (
                    self.db.query(User)
                    .filter(User.registration_number == raw_reg, User.id != user.id)
                    .first()
                )
                if conflict:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Já existe um usuário com essa matrícula.",
                    )
                user.registration_number = raw_reg[:20]

        if payload.name is not None and payload.name.strip():
            user.name = payload.name.strip()

        if payload.status_public_id is not None:
            user.status_id = self._resolve_status_id(payload.status_public_id)

        if user.user_type == "requester" and payload.requester is not None:
            req = user.requester
            if not req:
                req = Requester(user_id=user.id)
                self.db.add(req)
                self.db.flush()

            if payload.requester.job_public_id is not None:
                job = self._resolve_job(payload.requester.job_public_id or None)
                req.job_id = job.id if job else None

            if payload.requester.department_public_id is not None:
                dept = self._resolve_department(
                    payload.requester.department_public_id or None
                )
                req.department_id = dept.id if dept else None

            if payload.requester.document_number is not None:
                cpf_digits = _only_digits(payload.requester.document_number)
                if cpf_digits:
                    conflict_cpf = (
                        self.db.query(Requester)
                        .filter(
                            Requester.document_number == cpf_digits,
                            Requester.user_id != user.id,
                        )
                        .first()
                    )
                    if conflict_cpf:
                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail="Já existe um colaborador cadastrado com esse CPF.",
                        )
                    req.document_number = cpf_digits[:20]
                else:
                    req.document_number = None

            if payload.requester.phone is not None:
                req.phone = payload.requester.phone.strip() or None

            user.qr_code = _generate_qr_code_base64(
                req.document_number, user.registration_number
            )

        elif user.user_type == "system_user" and payload.system_user is not None:
            sys_u = user.system_user
            if not sys_u:
                sys_u = SystemUser(
                    user_id=user.id,
                    email=payload.system_user.email.strip(),
                    password_hash=secrets.token_hex(32),
                    role=payload.system_user.role,
                )
                self.db.add(sys_u)
            else:
                if payload.system_user.email:
                    clean_email = payload.system_user.email.strip()
                    conflict_email = (
                        self.db.query(SystemUser)
                        .filter(
                            SystemUser.email == clean_email,
                            SystemUser.user_id != user.id,
                        )
                        .first()
                    )
                    if conflict_email:
                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail="Já existe um usuário do sistema com esse e-mail.",
                        )
                    sys_u.email = clean_email
                if payload.system_user.role:
                    sys_u.role = payload.system_user.role

            user.qr_code = _generate_qr_code_base64(None, user.registration_number)

        saved_user = self._save_and_refresh(user)
        return self._to_response(saved_user)

    def delete_user(self, user_public_id: str) -> None:
        user = self.user_repo.get_by_public_id(user_public_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário não encontrado.",
            )
        self.db.delete(user)
        self.db.commit()