from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from fastapi.security import OAuth2PasswordRequestForm
from redis_fastapi import AsyncRedisDep
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.logger import logger
from app.model import models
from app.schema import schemas
from app.security import oauth2, totp

# Implementing Argon2 password hashing
from app.util import utils

router = APIRouter(prefix="/auth", tags=["Authentication"])

DbSession = Annotated[AsyncSession, Depends(get_db)]
CurrentUser = Annotated[schemas.TokenData, Depends(oauth2.get_current_user)]


# (Authentication routes can be added here in the future)
@router.post("/login", response_model=schemas.Token)
async def login(
    db: DbSession,
    user_credentials: Annotated[OAuth2PasswordRequestForm, Depends()],
):
    """Authenticate user and return JWT token.
    Arguments:
        db (AsyncSession): The database session.
        user_credentials (OAuth2PasswordRequestForm): The user's login credentials.
    Returns:
        dict: A dictionary containing the access token and token type.
    Raises:
        HTTPException: If the user does not exist or the credentials are invalid.
    """
    # query the database to find user by email
    stmt = select(models.UserJWT).where(
        models.UserJWT.email == user_credentials.username
    )

    # Execute the query and fetch the user from the database
    result = await db.execute(stmt)

    # retrive the user
    user = result.scalar_one_or_none()

    if not user or not await run_in_threadpool(
        utils.verify_password, user.secret, user_credentials.password
    ):
        logger.warning(f"Login failed for email: {user_credentials.username}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Credentials"
        )

    if user.is_2fa_enabled:
        # Generate a pre-auth token for 2FA
        pre_auth_token = oauth2.create_pre_auth_token(data={"sub": str(user.id)})

        logger.info(f"User with email: {user_credentials.username} requires 2FA")
        return schemas.Token(pre_auth_token=pre_auth_token, requires_2fa=True)

    # Creating a JWT token
    # data that we want to include in the token
    data = {"sub": str(user.id)}

    # create access token with the data required
    access_token = oauth2.create_access_token(data=data)

    logger.info(f"User logged in with email: {user_credentials.username}")
    return schemas.Token(access_token=access_token, requires_2fa=False)


@router.post("/2fa/setup", response_model=schemas.TOTPSetupOut)
async def setup_2fa(
    current_user: CurrentUser,
    db: DbSession,
):
    """
    Setup Two-Factor Authentication (2FA) for the current user.
    Arguments:
        current_user (schemas.TokenData): The current user's token data.
        db (AsyncSession): The database session.
    Returns:
        schemas.TOTPSetupOut: The TOTP secret and provisioning URI for 2FA setup.
    """
    stmt = select(models.UserJWT).where(models.UserJWT.id == current_user.id)
    user = (await db.execute(stmt)).scalar_one_or_none()

    if not user:
        logger.error(f"User with ID {current_user.id} not found for 2FA setup.")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found"
        )

    # Generate a new TOTP secret
    plain_secret = totp.generate_totp_secret()

    # Encrypt the TOTP secret and store it in the database
    user.totp_secret = totp.encrypt_totp_secret(plain_secret)
    user.is_2fa_enabled = False  # Ensure 2FA is not enabled until verified
    await db.commit()

    uri = totp.get_provisioning_uri(email=user.email, plain_secret=plain_secret)
    return schemas.TOTPSetupOut(secret=plain_secret, provisioning_uri=uri)


@router.post("/2fa/confirm", status_code=status.HTTP_200_OK)
async def confirm_2fa(
    payload: schemas.TOTPVerifyRequest,
    db: DbSession,
    current_user: CurrentUser,
):
    """
    Confirm Two-Factor Authentication (2FA) for the current user.
    Arguments:
        payload (schemas.TOTPVerifyRequest): The TOTP code provided by the user.
        db (AsyncSession): The database session.
        current_user (schemas.TokenData): The current user's token data.

    Returns:
        dict: A dictionary indicating successful 2FA confirmation.
    """
    stmt = select(models.UserJWT).where(models.UserJWT.id == current_user.id)
    user = (await db.execute(stmt)).scalar_one_or_none()

    if not user or not user.totp_secret:
        logger.error(f"User with ID {current_user.id} not found for 2FA confirmation.")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="2FA setup not initiated for this user",
        )

    # Verify the TOTP code
    if not totp.verify_totp_code(user.totp_secret, payload.code):
        logger.warning(f"Invalid TOTP code for user with ID {current_user.id}.")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid 2FA code",
        )

    # Enable 2FA for the user
    user.is_2fa_enabled = True
    await db.commit()

    logger.info(f"User with ID {current_user.id} successfully confirmed 2FA.")
    return {"detail": "2FA confirmed successfully"}


@router.post("/2fa/verify", response_model=schemas.Token)
async def verify_2fa_login(
    payload: schemas.TOTPConfirmLoginRequest,
    db: DbSession,
    redis: AsyncRedisDep,
):
    """
    Verify Two-Factor Authentication (2FA) during login.
    Arguments:
        payload (schemas.TOTPConfirmLoginRequest):
            The pre-auth token and TOTP code provided by the user.
        db (AsyncSession): The database session.
        redis (AsyncRedisDep): The Redis dependency for token blacklisting.
    Returns:
        schemas.Token: A dictionary containing the access token and token type.
    Raises:
        HTTPException: If the pre-auth token is invalid or the TOTP code is incorrect.
    """
    # Verify the pre-auth token
    try:
        token_data = oauth2.verify_access_token(
            payload.pre_auth_token,
            expected_scope="pre_auth",
            credentials_exceptions=HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid pre-auth token",
                headers={"WWW-Authenticate": "Bearer"},
            ),
        )
    except HTTPException as e:
        logger.warning(f"Invalid pre-auth token during 2FA verification: {e.detail}")
        raise

    # Reject if this pre-auth token has already been used (blacklisted)
    if await redis.exists(f"blacklist:{token_data.jti}"):
        logger.warning(
            f"Pre-auth token with jti {token_data.jti} has already been used."
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Pre-auth token has already been used",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Retrieve the user from the database
    stmt = select(models.UserJWT).where(models.UserJWT.id == token_data.id)
    user = (await db.execute(stmt)).scalar_one_or_none()

    if not user or not user.is_2fa_enabled or not user.totp_secret:
        logger.error(f"User with ID {token_data.id} not found for 2FA verification.")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found or 2FA not set up",
        )

    # Verify the TOTP code
    if not totp.verify_totp_code(user.totp_secret, payload.code):
        logger.warning(f"Invalid TOTP code for user with ID {token_data.id}.")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid 2FA code",
        )

    # Blacklist the pre-auth token for its remaining TTL (<= 5 minutes)
    remaining_ttl = int(token_data.exp - datetime.now(tz=UTC).timestamp())
    if remaining_ttl > 0:
        await redis.setex(
            f"blacklist:{token_data.jti}",
            remaining_ttl,
            "used",
        )

    # Create an access token for the user
    access_token = oauth2.create_access_token(data={"sub": str(user.id)})

    logger.info(f"User with ID {user.id} successfully logged in with 2FA.")
    return schemas.Token(access_token=access_token, requires_2fa=False)


@router.post("/logout", status_code=status.HTTP_200_OK)
async def logout(
    current_user: CurrentUser,
    redis: AsyncRedisDep,
):
    """
    Logout the current user by blacklisting their JWT token.
    Arguments:
        current_user (schemas.TokenData): The current user's token data.
        redis (AsyncRedisDep): The Redis dependency for token blacklisting.
    Returns:
        dict: A dictionary indicating successful logout.
    """
    remaining_ttl = int(current_user.exp - datetime.now(tz=UTC).timestamp())
    # Blacklist the token by storing its jti in Redis with an expiration time
    if remaining_ttl > 0:
        await redis.setex(
            f"blacklist:{current_user.jti}",
            remaining_ttl,
            "revoked",
        )
    logger.info(f"User with ID {current_user.id} logged out successfully.")
    return {"detail": "Successfully logged out"}
