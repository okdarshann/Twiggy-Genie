from datetime import datetime, timezone
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import CommerceSettings, get_commerce_settings
from app.core.security import InvalidToken
from app.database.session import get_db
from app.models import User
from app.services.auth import authenticate_token

bearer = HTTPBearer(auto_error=False)
DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(
    session: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    try:
        if credentials is None:
            raise InvalidToken
        return authenticate_token(session, credentials.credentials)
    except InvalidToken:
        raise HTTPException(401, "Invalid or missing token",
                            headers={"WWW-Authenticate": "Bearer"}) from None


CurrentUser = Annotated[User, Depends(get_current_user)]
Commerce = Annotated[CommerceSettings, Depends(get_commerce_settings)]


def get_now() -> datetime:
    """Overridden in tests to make time deterministic."""
    return datetime.now(timezone.utc)


Now = Annotated[datetime, Depends(get_now)]
