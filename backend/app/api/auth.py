from fastapi import APIRouter, HTTPException

from app.api.dependencies import CurrentUser, DbSession
from app.schemas.auth import (EvalTokenRequest, EvalTokenResponse, LoginRequest,
                              RegisterRequest, TokenResponse, UserResponse)
from app.services import auth

router = APIRouter(prefix="/api")


@router.post("/auth/register", response_model=UserResponse, status_code=201)
def register(data: RegisterRequest, session: DbSession):
    try:
        return auth.register(session, data)
    except auth.EmailAlreadyRegistered:
        raise HTTPException(409, "Email is already registered") from None


@router.post("/auth/login", response_model=TokenResponse)
def login(data: LoginRequest, session: DbSession):
    try:
        return TokenResponse(access_token=auth.login(session, data))
    except auth.InvalidCredentials:
        raise HTTPException(401, "Incorrect email or password") from None


@router.get("/auth/me", response_model=UserResponse)
def me(user: CurrentUser):
    return user


@router.post("/eval/token", response_model=EvalTokenResponse)
def evaluation_token(data: EvalTokenRequest, session: DbSession):
    """Mandatory competition endpoint. Do not rename, disable or extend the response."""
    return EvalTokenResponse(token=auth.create_evaluation_token(session, data))
