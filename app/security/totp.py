import pyotp
from cryptography.fernet import Fernet

from app.core.config import settings

_fernet = Fernet(settings.TOTP_ENCRYPTION_KEY.encode())


def generate_totp_secret() -> str:
    """
    Generate a new TOTP secret key.
    """
    return pyotp.random_base32()


def encrypt_totp_secret(plain_secret: str) -> str:
    """
    Encrypt the TOTP secret using Fernet symmetric encryption.
    Arguments:
        plain_secret (str): The plain TOTP secret to encrypt.
    Returns:
        str: The encrypted TOTP secret.
    """
    return _fernet.encrypt(plain_secret.encode()).decode()


def decrypt_totp_secret(encrypted_secret: str) -> str:
    """
    Decrypt the TOTP secret using Fernet symmetric encryption.
    Arguments:
        encrypted_secret (str): The encrypted TOTP secret to decrypt.
    Returns:
        str: The decrypted TOTP secret.
    """
    return _fernet.decrypt(encrypted_secret.encode()).decode()


def get_provisioning_uri(
    email: str, plain_secret: str, issuer_name: str = settings.PROJECT_NAME
) -> str:
    """
    Generate a provisioning URI for the TOTP secret.
    This URI can be used to generate a QR code for
    the user to scan with their authenticator app.
    Arguments:
        email (str): The user's email address.
        plain_secret (str): The plain TOTP secret.
        issuer_name (str): The name of the issuer (default is the project name).
    Returns:
        str: The provisioning URI.
    """
    totp = pyotp.TOTP(plain_secret)
    return totp.provisioning_uri(name=email, issuer_name=issuer_name)


def verify_totp_code(encrypted_secret: str, code: str) -> bool:
    """
    Verify a TOTP code against the provided TOTP secret.
    Arguments:
        encrypted_secret (str): The encrypted TOTP secret.
        code (str): The TOTP code to verify.
    Returns:
        bool: True if the code is valid, False otherwise.
    """
    plain_secret = decrypt_totp_secret(encrypted_secret)
    totp = pyotp.TOTP(plain_secret)
    # valid_window=1 allows +- 30s clock drift on mobile devices,
    # which is a common practice for TOTP verification.
    return totp.verify(code, valid_window=1)
