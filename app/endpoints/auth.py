from urllib.parse import quote, urlparse, urlunparse

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.sso import (
    build_current_url,
    clear_sso_cache,
    get_current_operator,
)
from app.repositories.user_repository import UserRepository
from app.schemas.auth_schema import (
    AuthMePayload,
    AuthMeResponse,
    LogoutPayload,
    LogoutResponse,
    SsoFallbackLoginPayload,
    SsoFallbackLoginResponse,
    SsoUserResponse,
)
from app.services.auth_service import AuthService

router = APIRouter()


def _sanitize_sso_redirect(request: Request, candidate: str | None) -> str:
    """Garante URL https:// em host *.hefranca.com.br (ou fallback da requisição atual)."""
    fallback = build_current_url(request, include_sso_flag=True)
    if not candidate:
        return fallback

    parsed = urlparse(candidate.strip())
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host or not (host == "hefranca.com.br" or host.endswith(".hefranca.com.br")):
        return fallback

    port_suffix = f":{parsed.port}" if parsed.port else ""
    netloc = f"{host}{port_suffix}"
    path = parsed.path or "/"
    return urlunparse(("https", netloc, path, "", parsed.query, ""))


@router.get(
    "/me",
    response_model=AuthMeResponse,
    status_code=status.HTTP_200_OK,
)
def get_me(
    request: Request,
    db: Session = Depends(get_db),
    operator=Depends(get_current_operator),
) -> AuthMeResponse:
    """Retorna os dados da sessão SSO autenticada consultando admin no banco via AuthService."""
    sso_user = getattr(operator, "sso_user", {}) or {}
    raw_login = sso_user.get("login") or sso_user.get("sam_account_name") or ""
    normalized_login = str(raw_login).lower().strip() or None

    user_repository = UserRepository(db)
    auth_service = AuthService(db=db, user_repository=user_repository)
    is_admin = auth_service.is_user_admin(sso_user=sso_user, operator=operator)

    # Nunca retornar cpf ou numcad para o navegador
    safe_user = SsoUserResponse(
        login=normalized_login,
        sam_account_name=sso_user.get("sam_account_name"),
        user_principal_name=sso_user.get("user_principal_name"),
        display_name=sso_user.get("display_name") or getattr(operator, "name", ""),
        mail=sso_user.get("mail"),
        department=sso_user.get("department"),
        title=sso_user.get("title"),
        office=sso_user.get("office"),
        is_admin=is_admin,
    )
    payload = AuthMePayload(authenticated=True, user=safe_user)
    return AuthMeResponse(
        success=True,
        message="Sessão SSO autenticada com sucesso.",
        data=payload,
    )


@router.get("/login")
def sso_login_redirect(
    request: Request,
    redirect: str | None = None,
) -> Response:
    """Redireciona para o gateway SSO ou retorna fallback manual caso já tenha retornado com _sso=1."""
    has_sso_flag = (
        "_sso=1" in request.query_params.values()
        or request.query_params.get("_sso") == "1"
    )
    if has_sso_flag:
        clean_url = _sanitize_sso_redirect(
            request,
            redirect or build_current_url(request, include_sso_flag=False),
        )
        fallback_url = (
            f"{settings.SSO_GATEWAY_URL.rstrip('/')}/entrar.php"
            f"?redirect={quote(clean_url, safe='')}"
        )
        fallback_payload = SsoFallbackLoginPayload(
            authenticated=False,
            fallback_login_url=fallback_url,
        )
        response_body = SsoFallbackLoginResponse(
            success=False,
            message="Não foi possível entrar automaticamente.",
            data=fallback_payload,
        )
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content=response_body.model_dump(),
        )

    target_url = _sanitize_sso_redirect(request, redirect)
    login_url = (
        f"{settings.SSO_GATEWAY_URL.rstrip('/')}/login.php"
        f"?redirect={quote(target_url, safe='')}"
    )
    return RedirectResponse(url=login_url, status_code=status.HTTP_302_FOUND)


@router.post(
    "/logout",
    response_model=LogoutResponse,
    status_code=status.HTTP_200_OK,
)
def logout_local_session(request: Request, response: Response) -> LogoutResponse:
    """
    Encerra apenas a sessão local/cache deste sistema.
    Não chama /api/logout.php do gateway para não deslogar outros sistemas do HEF.
    """
    cookie_val = request.cookies.get(settings.SSO_COOKIE_NAME)
    clear_sso_cache(cookie_val)
    response.delete_cookie(key="token", path="/")
    response.delete_cookie(key="access_token", path="/")
    return LogoutResponse(
        success=True,
        message="Sessão local encerrada.",
        data=LogoutPayload(logged_out=True),
    )