from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Optional
from jose import jwt, JWTError
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.database import get_db

if TYPE_CHECKING:
    from app.models.user import User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def get_current_operator(
    request: Request,
    token: Optional[str] = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> "User":
    from app.models.user import User

    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token ou sessão SSO inválido ou expirado",
        headers={"WWW-Authenticate": "Bearer"},
    )

    # 1. Tenta autenticação via Bearer Token JWT
    if token:
        try:
            payload = jwt.decode(
                token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
            )
            user_public_id: str | None = payload.get("sub")
            if not user_public_id:
                raise credentials_exception
        except JWTError:
            raise credentials_exception

        user = (
            db.query(User)
            .filter(User.public_id == user_public_id)
            .first()
        )
        if not user:
            raise credentials_exception
        return user

    # 2. Fallback para sessão SSO ativa (cookie / gateway)
    from app.core.sso import get_sso_user_from_request  # ajuste se o nome da função no seu sso.py for outro

    sso_user = get_sso_user_from_request(request)
    if not sso_user:
        raise credentials_exception

    numcad = str(sso_user.get("numcad") or "").strip()
    login = str(sso_user.get("login") or sso_user.get("sam_account_name") or "").strip()

    user = None
    if numcad:
        user = db.query(User).filter(User.registration_number == numcad).first()
    if not user and login:
        user = db.query(User).filter(User.registration_number == login).first()

    if not user:
        raise credentials_exception

    return user