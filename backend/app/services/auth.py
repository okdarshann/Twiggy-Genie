import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (InvalidToken, create_access_token, decode_access_token,
                               hash_password, verify_password)
from app.models import User, UserProfile
from app.schemas.auth import EvalTokenRequest, LoginRequest, RegisterRequest


class EmailAlreadyRegistered(Exception):
    pass


class InvalidCredentials(Exception):
    pass


def register(session: Session, data: RegisterRequest) -> User:
    user = User(
        email=data.email.lower(),
        password_hash=hash_password(data.password.get_secret_value()),
        display_name=data.display_name,
        account_type="regular",
        profile=UserProfile(allergens=[]),
    )
    session.add(user)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        if constraint == "uq_users_email":
            raise EmailAlreadyRegistered from exc
        raise
    return user


def login(session: Session, data: LoginRequest) -> str:
    user = session.scalar(select(User).where(User.email == data.email.lower()))
    valid = verify_password(data.password.get_secret_value(), user.password_hash if user else None)
    if not user or not valid or not user.is_active:
        raise InvalidCredentials
    return create_access_token(user.id, get_settings().access_token_expire_minutes)


def create_evaluation_token(session: Session, data: EvalTokenRequest) -> str:
    user_id = uuid.uuid4()
    session.add(User(
        id=user_id,
        display_name=f"eval-{user_id.hex[:8]}",
        account_type="evaluation",
        profile=UserProfile(diet=data.diet.value, allergens=data.allergens,
                            city=data.city, default_budget=data.budget),
    ))
    token = create_access_token(user_id, get_settings().eval_token_expire_minutes)
    session.commit()
    return token


def authenticate_token(session: Session, token: str) -> User:
    """Shared by the REST API and, in Phase 5, the MCP server."""
    user = session.get(User, decode_access_token(token))
    if user is None or not user.is_active:
        raise InvalidToken
    return user
