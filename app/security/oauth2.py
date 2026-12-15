import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

# from zoneinfo import ZoneInfo
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jwt import PyJWTError
from redis_fastapi import AsyncRedisDep

from app.core.config import settings
from app.schema import schemas

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")

# Define the IST timezone
# IST_TZ = ZoneInfo("Asia/Kolkata")


# Function to create JWT token
def create_token(
    data: dict,
    expires_delta: timedelta = settings.ACCESS_TOKEN_EXPIRE_MINUTES,
    scope: str = "access",
) -> str:
    """Create a JWT token with the given data and expiration.
    Arguments:
        data (dict): The data to include in the token payload.
        expires_delta (timedelta): The expiration time for the token.
        scope (str): The scope of the token (default is "access").
    Returns:
        str: The encoded JWT token.
    """
    # Create a copy of the data dictionary
    to_encode = data.copy()

    # Set the expiration time in UTC timezone
    expire = datetime.now(tz=UTC) + expires_delta

    # Add the expiration time, jti, and scope to the payload
    to_encode.update({"exp": expire, "jti": str(uuid.uuid4()), "scope": scope})

    # Encode the JWT token
    encoded_jwt = jwt.encode(
        payload=to_encode, key=settings.SECRET_KEY, algorithm=settings.ALGORITHM
    )
    return encoded_jwt


# Function to create JWT access token
def create_access_token(data: dict) -> str:
    """
    Create a JWT access token with the given data.
    Arguments:
        data (dict): The data to include in the token payload.
    Returns:
        str: The encoded JWT token.
    """
    return create_token(
        data=data,
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
        scope="access",
    )


# Function to create JWT pre-authentication token
def create_pre_auth_token(data: dict) -> str:
    """
    Create a JWT pre-authentication token with the given data.
    Arguments:
        data (dict): The data to include in the token payload.
    Returns:
        str: The encoded JWT token.
    """
    return create_token(
        data=data,
        expires_delta=timedelta(minutes=settings.PRE_AUTH_TOKEN_EXPIRE_MINUTES),
        scope="pre_auth",
    )


# Function to verify JWT access token
def verify_access_token(
    token: str, expected_scope: str, credentials_exceptions
) -> schemas.TokenData:
    """
    Verify a JWT access token and return the token data.
    Arguments:
        token (str): The JWT token to verify.
        expected_scope (str): The expected scope of the token.
        credentials_exceptions (HTTPException):
            The exception to raise if credentials are invalid.
    Returns:
        schemas.TokenData: The verified token data.
    """
    try:
        # Decode the JWT token
        payload = jwt.decode(
            jwt=token, key=settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )

        # Extract the user_id from the payload
        user_id: uuid.UUID = payload.get("sub")
        jti = payload.get("jti")
        exp = payload.get("exp")
        scope = payload.get("scope")

        if not user_id or not jti or scope != expected_scope:
            raise credentials_exceptions

        # validate the token data format using Pydantic schema
        token_data = schemas.TokenData(id=user_id, jti=jti, exp=exp)
        # return the token data
        return token_data

    except PyJWTError as err:
        raise credentials_exceptions from err


# Dependency to get the current user from the token
async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)], redis: AsyncRedisDep
) -> schemas.TokenData:
    credits_exceptions = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    token_data = verify_access_token(
        token,
        expected_scope="access",
        credentials_exceptions=credits_exceptions,
    )

    if await redis.exists(f"blacklist:{token_data.jti}"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return token_data
