# from typing import Optional
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr

from app.model.models import UserPriority


class UserCreate(BaseModel):
    email: EmailStr
    # phone_number: Optional[str] = None
    phone_number: str | None = None
    secret: str
    priority: UserPriority = UserPriority.USER


class UserOut(BaseModel):
    id: uuid.UUID
    email: EmailStr
    priority: UserPriority
    # created_at: datetime = current_datetime_local

    # Modern Pydantic v2 configuration format
    model_config = ConfigDict(from_attributes=True)


class UserInfoUpdate(BaseModel):
    phone_number: str


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class Token(BaseModel):
    access_token: str | None = None
    pre_auth_token: str | None = None
    token_type: str = "bearer"
    requires_2fa: bool = False


class TokenData(BaseModel):
    id: uuid.UUID
    jti: str
    exp: int


class TOTPSetupOut(BaseModel):
    secret: str
    provisioning_uri: str


class TOTPVerifyRequest(BaseModel):
    code: str


class TOTPConfirmLoginRequest(BaseModel):
    pre_auth_token: str
    code: str
