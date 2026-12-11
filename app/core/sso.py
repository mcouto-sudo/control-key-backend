from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
import secrets
import time
import unicodedata
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import httpx
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db

logger = logging.getLogger(__name__)

CACHE_DIR = Path(__file__).resolve().parent.parent.parent / "storage" / "sso"
DEFAULT_COOKIE_NAME = "__Secure-HEF_SSO"


def _normalize_text(value: str) -> str:
    nfkd = unicodedata.normalize("NFKD", value)
    without_accents = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return without_accents.upper().strip()


def _get_sso_cookie_name() -> str:
    raw_name = getattr(settings, "SSO_COOKIE_NAME", DEFAULT_COOKIE_NAME)
    if isinstance(raw_name, str) and raw_name.strip():
        return raw_name.strip()
    return DEFAULT_COOKIE_NAME


def _is_same_origin_post(request: Request) -> bool:
    if request.method.upper() != "POST":
        return True

    sec_fetch_site = (request.headers.get("sec-fetch-site") or "").strip().lower()
    if sec_fetch_site and sec_fetch_site not in {"same-origin", "none"}:
        return False

    origin = (request.headers.get("origin") or "").strip()
    if not origin:
        return True

    origin_host = (urlparse(origin).hostname or "").lower().rstrip(".")
    req_host = (
        (request.headers.get("x-forwarded-host") or request.headers.get("host") or "")
        .split(",")[0]
        .split(":")[0]
        .strip()
        .lower()
        .rstrip(".")
    )
    return bool(origin_host and req_host and origin_host == req_host)


def _is_local_dev(request: Request) -> bool:
    if not bool(getattr(settings, "SSO_DEV_SIMULATE", False)):
        return False

    host = (
        (request.headers.get("x-forwarded-host") or request.headers.get("host") or "")
        .split(",")[0]
        .split(":")[0]
        .strip()
        .lower()
    )
    client_ip = request.client.host if request.client else ""
    has_xff = "x-forwarded-for" in request.headers
    return (
        host in {"localhost", "127.0.0.1", "::1"}
        and client_ip in {"127.0.0.1", "::1"}
        and not has_xff
    )


def build_current_url(request: Request, include_sso_flag: bool) -> str:
    parsed = urlparse(str(request.url))
    query_items = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if k != "_sso"
    ]
    if include_sso_flag:
        query_items.append(("_sso", "1"))
    new_query = urlencode(query_items)

    host = (
        request.headers.get("x-forwarded-host")
        or request.headers.get("host")
        or parsed.netloc
    ).split(",")[0].strip()
    scheme = (
        "https"
        if include_sso_flag
        else (request.headers.get("x-forwarded-proto") or parsed.scheme or "https")
    )
    path = parsed.path or "/"
    return urlunparse((scheme, host, path, "", new_query, ""))


def _cache_file_for_cookie(cookie_value: str) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(cookie_value.encode("utf-8")).hexdigest()
    return CACHE_DIR / f"{digest}.json"


def clear_sso_cache(cookie_value: str | None = None) -> None:
    if not CACHE_DIR.exists():
        return
    if cookie_value:
        path = _cache_file_for_cookie(cookie_value)
        if path.exists():
            path.unlink(missing_ok=True)
        return
    for file in CACHE_DIR.glob("*.json"):
        file.unlink(missing_ok=True)


def consult_sso_session(cookie_value: str) -> dict[str, Any] | None | bool:
    """
    Retorna:
    - dict com dados do usuário (HTTP 200 & authenticated=true)
    - None = sem sessão / cookie inválido (HTTP 401)
    - False = gateway indisponível (HTTP >= 500 ou erro de rede)
    """
    if not cookie_value or len(cookie_value) < 16 or len(cookie_value) > 256:
        return None

    revalidate_seconds = int(getattr(settings, "SSO_REVALIDATE_SECONDS", 120) or 120)
    gateway_url = str(getattr(settings, "SSO_GATEWAY_URL", "") or "").rstrip("/")
    cookie_name = _get_sso_cookie_name()

    if not gateway_url:
        logger.error("[sso] SSO_GATEWAY_URL não configurado.")
        return False

    cache_path = _cache_file_for_cookie(cookie_value)
    if cache_path.is_file():
        try:
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            if (
                isinstance(cached, dict)
                and (time.time() - float(cached.get("cached_at", 0)))
                < revalidate_seconds
            ):
                user_data = cached.get("user")
                if isinstance(user_data, dict):
                    return user_data
        except Exception:
            pass

    url = f"{gateway_url}/api/session.php"
    headers = {
        "Accept": "application/json",
        "Cookie": f"{cookie_name}={cookie_value}",
    }
    ca_bundle = getattr(settings, "SSO_CA_BUNDLE", None)
    verify: bool | str = (
        ca_bundle if isinstance(ca_bundle, str) and ca_bundle.strip() else True
    )

    try:
        with httpx.Client(
            timeout=httpx.Timeout(8.0, connect=5.0),
            follow_redirects=False,
            verify=verify,
        ) as client:
            resp = client.get(url, headers=headers)
    except httpx.HTTPError as exc:
        logger.warning("[sso] gateway indisponível (erro de rede): %s", exc)
        return False

    if resp.status_code == 0 or resp.status_code >= 500:
        logger.warning("[sso] gateway indisponível (HTTP %s)", resp.status_code)
        return False

    try:
        payload = resp.json()
    except ValueError:
        cache_path.unlink(missing_ok=True)
        return None

    if (
        resp.status_code != 200
        or not isinstance(payload, dict)
        or payload.get("authenticated") is not True
    ):
        cache_path.unlink(missing_ok=True)
        return None

    raw_user = payload.get("user")
    if not isinstance(raw_user, dict):
        cache_path.unlink(missing_ok=True)
        return None

    user = dict(raw_user)
    user["login"] = str(user.get("sam_account_name") or "").lower().strip()

    cache_payload = {"cached_at": time.time(), "user": user}
    cache_path.write_text(
        json.dumps(cache_payload, ensure_ascii=False), encoding="utf-8"
    )
    return user


def has_permission(sso_user: dict[str, Any], scope: str = "acesso") -> bool:
    if scope == "admin":
        groups = getattr(settings, "SSO_ADMIN_GROUPS", []) or []
        departments = getattr(settings, "SSO_ADMIN_DEPARTMENTS", []) or []
        users = getattr(settings, "SSO_ADMIN_USERS", []) or []
    else:
        groups = getattr(settings, "SSO_ACCESS_GROUPS", []) or []
        departments = getattr(settings, "SSO_ACCESS_DEPARTMENTS", []) or []
        users = getattr(settings, "SSO_ACCESS_USERS", []) or []

    if scope == "acesso" and not (groups or departments or users):
        return True

    login = (
        str(sso_user.get("sam_account_name") or sso_user.get("login") or "")
        .lower()
        .strip()
    )
    if login and login in {str(u).lower().strip() for u in users}:
        return True

    user_groups = {str(g).lower().strip() for g in (sso_user.get("groups") or [])}
    if user_groups.intersection({str(g).lower().strip() for g in groups}):
        return True

    office_norm = _normalize_text(str(sso_user.get("office") or ""))
    if office_norm and any(
        _normalize_text(str(dep)) in office_norm for dep in departments
    ):
        return True

    return False


def _resolve_active_user_status_id(db: Session) -> int:
    from app.models.status import Status

    status_row = (
        db.query(Status)
        .filter(Status.entity == "tb_users", Status.name == "ativo")
        .first()
    )
    if status_row:
        return int(status_row.id)

    fallback = db.query(Status).filter(Status.id == 9).first()
    return int(fallback.id) if fallback else 1


def _sync_local_operator(db: Session, sso_user: dict[str, Any]):
    from app.models.user import SystemUser, User

    login = (
        str(sso_user.get("sam_account_name") or sso_user.get("login") or "")
        .lower()
        .strip()
    )
    numcad = str(sso_user.get("numcad") or "").strip()
    registration = (numcad or login or "SSO_USER")[:20]
    display_name = str(sso_user.get("display_name") or login or "Usuário SSO")[:100]
    email = str(sso_user.get("mail") or "").strip()
    is_admin = has_permission(sso_user, scope="admin")
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    candidates = [c for c in {registration, login} if c]
    operator = (
        db.query(User)
        .filter(User.registration_number.in_(candidates))
        .first()
        if candidates
        else None
    )

    if not operator and email:
        sys_existing = (
            db.query(SystemUser)
            .filter(SystemUser.email == email[:100])
            .first()
        )
        if sys_existing and sys_existing.user:
            operator = sys_existing.user

    if not operator:
        operator = User(
            registration_number=registration,
            name=display_name,
            user_type="system_user",
            status_id=_resolve_active_user_status_id(db),
        )
        db.add(operator)
        db.flush()
    else:
        operator.name = display_name
        if operator.user_type != "system_user":
            operator.user_type = "system_user"

    if email:
        sys_user = (
            db.query(SystemUser)
            .filter(SystemUser.user_id == operator.id)
            .first()
        )
        if not sys_user:
            email_conflict = (
                db.query(SystemUser)
                .filter(SystemUser.email == email[:100])
                .first()
            )
            if not email_conflict:
                sys_user = SystemUser(
                    user_id=operator.id,
                    email=email[:100],
                    password_hash=secrets.token_hex(32),
                    last_login=now,
                )
                db.add(sys_user)
                db.flush()
        else:
            sys_user.last_login = now

        if sys_user and is_admin:
            try:
                from app.models.permission import Role, SystemUserRole

                admin_role = (
                    db.query(Role)
                    .filter(Role.code.in_(["admin", "ADMIN", "administrator", "ADMINISTRATOR"]))
                    .first()
                )
                if admin_role:
                    existing_link = (
                        db.query(SystemUserRole)
                        .filter(
                            SystemUserRole.system_user_id == sys_user.id,
                            SystemUserRole.role_id == admin_role.id,
                        )
                        .first()
                    )
                    if not existing_link:
                        db.add(
                            SystemUserRole(
                                system_user_id=sys_user.id,
                                role_id=admin_role.id,
                            )
                        )
            except Exception:
                logger.debug("[sso] vínculo automático de role admin ignorado", exc_info=True)

    db.commit()
    db.refresh(operator)

    setattr(operator, "sso_user", sso_user)
    setattr(operator, "sso_login", login)
    setattr(operator, "display_name", display_name)
    return operator


def get_current_operator(request: Request, db: Session = Depends(get_db)):
    if not _is_same_origin_post(request):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Requisição de outra origem recusada.",
        )

    dev_user = getattr(settings, "SSO_DEV_USER", None)
    if _is_local_dev(request) and isinstance(dev_user, dict):
        return _sync_local_operator(db, dev_user)

    cookie_name = _get_sso_cookie_name()
    raw_cookie = request.cookies.get(cookie_name)
    cookie_val = raw_cookie.strip() if isinstance(raw_cookie, str) else ""
    sso_user = consult_sso_session(cookie_val) if cookie_val else None

    if sso_user is False:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Serviço de login indisponível. Tente novamente em instantes.",
        )

    if sso_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sessão SSO ausente ou expirada.",
        )

    if sso_user.get("account_enabled") is not True:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Conta desabilitada no domínio.",
        )

    if not has_permission(sso_user, scope="acesso"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Usuário sem permissão para acessar este sistema.",
        )

    return _sync_local_operator(db, sso_user)


def require_admin(operator=Depends(get_current_operator)):
    sso_user = getattr(operator, "sso_user", {}) or {}
    if not has_permission(sso_user, scope="admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso restrito a administradores.",
        )
    return operator