import uuid
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, StringConstraints

from app.schemas.profile import Allergens, Budget, City, Diet

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: SecretStr = Field(min_length=8, max_length=128)
    display_name: Name


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: SecretStr = Field(max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: str | None
    display_name: str
    account_type: str


class EvalTokenRequest(BaseModel):
    """Fixed competition contract. Unknown extra keys are ignored."""
    diet: Diet
    allergens: Allergens
    city: City
    budget: Budget


class EvalTokenResponse(BaseModel):
    token: str
