import argon2
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHash, VerifyMismatchError

from app.core.config import settings
from app.logger import logger

# Configure the algorithm
password_hasher = PasswordHasher(
    time_cost=settings.TIME_COST,  # Number of iterations
    memory_cost=settings.MEMORY_COST,  # 100 MB in KiB
    parallelism=settings.PARALLELISM,  # Number of parallel threads
    hash_len=settings.HASH_LEN,  # Length of the hash in bytes
    salt_len=settings.SALT_LEN,  # Length of the salt in bytes
    type=argon2.Type.ID,
)


# Complete hashing function with parameters
def hash_password(password):
    return password_hasher.hash(password)


# Complete verification function
# # Example usage
# password = "super_secret_password"
# hash_result = hash_password(password)
# print(f"Hashed password: {hash_result}")

# # This will produce something like:
# # $argon2id$v=19$m=102400,t=2,p=8$RTRrSEl2MTNpSnZ3ZmFpNg$wxJjHFEQpJXsLFO+T5xzHJGkUqJkL7SYgvUB4GQqKyQ
# # Which includes the algorithm, version, parameters, salt, and hash


def verify_password(stored_hash, provided_password):
    try:
        # The verify method returns True if the password matches
        # It raises an exception if the password doesn't match
        password_hasher.verify(stored_hash, provided_password)
        return True
    except VerifyMismatchError:
        # Password doesn't match
        return False
    except InvalidHash:
        # The stored hash has an invalid format
        logger.error("Invalid hash format. The hash may be corrupted.")
        # print("Invalid hash format. The hash may be corrupted.")
        return False


# # Example usage
# stored_hash = "$argon2id$v=19$m=102400,t=2,p=8$RTRrSEl2MTNpSnZ3ZmFpNg$wxJjHFEQpJXsLFO+T5xzHJGkUqJkL7SYgvUB4GQqKyQ"
# is_valid = verify_password(stored_hash, "super_secret_password")
# if is_valid:
#     print("Password is correct!")
# else:
#     print("Password is incorrect!")
