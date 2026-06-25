import base64
import hashlib
import os

from cryptography.fernet import Fernet


def _resolve_secret(secret=None):
    return (
        secret
        or os.getenv("FILE_ENCRYPTION_KEY")
        or os.getenv("SECRET_KEY")
        or "secd-file-encryption-key"
    )


def build_encryption_key(secret=None):
    digest = hashlib.sha256(_resolve_secret(secret).encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


def get_cipher(secret=None):
    return Fernet(build_encryption_key(secret))


def encrypt_bytes(payload, secret=None):
    return get_cipher(secret).encrypt(payload)


def decrypt_bytes(payload, secret=None):
    return get_cipher(secret).decrypt(payload)
