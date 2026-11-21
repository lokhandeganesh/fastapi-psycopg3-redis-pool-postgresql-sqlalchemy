import uuid
from datetime import datetime, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jwt import PyJWTError

from app.core.config import settings
from app.schema import schemas

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")

# Define the IST timezone
IST_TZ = ZoneInfo("Asia/Kolkata")


# Function to create JWT access token
def create_access_token(data: dict):
    # Create a copy of the data dictionary
    to_encode = data.copy()

    # Set the expiration time in IST timezone
    expire = datetime.now(tz=IST_TZ) + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )

    # Add the expiration time to the payload
    to_encode.update({"exp": expire})

    # Encode the JWT token
    encoded_jwt = jwt.encode(
        payload=to_encode, key=settings.SECRET_KEY, algorithm=settings.ALGORITHM
    )

    return encoded_jwt


# Function to verify JWT access token
def verify_access_token(token: str, credentials_exceptions):
    try:
        # Decode the JWT token
        payload = jwt.decode(
            jwt=token, key=settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )

        # Extract the user_id from the payload
        user_id: uuid.UUID = payload.get("sub")

        if user_id is None:
            raise credentials_exceptions

        # validate the token data format using Pydantic schema
        token_data = schemas.TokenData(id=user_id)
        # return the token data
        return token_data

    except PyJWTError:
        raise credentials_exceptions


# Dependency to get the current user from the token
def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
) -> schemas.TokenData:
    credentials_exceptions = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    return verify_access_token(token, credentials_exceptions)
