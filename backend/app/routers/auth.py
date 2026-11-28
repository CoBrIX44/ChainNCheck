from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import current_user
from app.models import AuditLog, User
from app.schemas import LoginIn, RegisterIn, UserOut
from app.security import COOKIE_NAME, create_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_session(response: Response, user: User) -> None:
    s = get_settings()
    response.set_cookie(
        COOKIE_NAME,
        create_token(user.id, user.role),
        httponly=True,
        secure=s.cookie_secure,
        samesite="lax",
        max_age=s.jwt_ttl_minutes * 60,
    )


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, response: Response, db: Session = Depends(get_db)) -> User:
    """Self-registration. The very first user becomes admin; nobody else may self-assign admin."""
    if db.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    is_first = (db.scalar(select(func.count()).select_from(User)) or 0) == 0
    if body.role == "admin" and not is_first:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin role cannot be self-assigned")
    user = User(
        email=body.email.lower(),
        name=body.name,
        password_hash=hash_password(body.password),
        role="admin" if is_first else body.role,
    )
    db.add(user)
    db.flush()
    db.add(AuditLog(user_id=user.id, action="user.register", target=str(user.id)))
    db.commit()
    _set_session(response, user)
    return user


@router.post("/login", response_model=UserOut)
def login(body: LoginIn, response: Response, db: Session = Depends(get_db)) -> User:
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not verify_password(user.password_hash, body.password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    _set_session(response, user)
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)) -> User:
    return user
