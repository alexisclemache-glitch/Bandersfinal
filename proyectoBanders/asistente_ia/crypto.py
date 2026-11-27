import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


def _cipher():
    key = settings.GEMINI_CREDENTIAL_ENCRYPTION_KEY
    if not key:
        secret_key = settings.SECRET_KEY
        if not secret_key:
            raise ImproperlyConfigured("Django SECRET_KEY is not configured.")
        key_material = hashlib.sha256(
            b"banders-gemini-api-key-v1:" + secret_key.encode("utf-8")
        ).digest()
        key = base64.urlsafe_b64encode(key_material).decode("ascii")
    try:
        return Fernet(key.encode("ascii"))
    except (UnicodeEncodeError, ValueError) as exc:
        raise ImproperlyConfigured(
            "GEMINI_CREDENTIAL_ENCRYPTION_KEY is invalid."
        ) from exc


def encrypt_api_key(api_key):
    return _cipher().encrypt(api_key.encode("utf-8")).decode("ascii")


def decrypt_api_key(encrypted_api_key):
    try:
        return _cipher().decrypt(encrypted_api_key.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeDecodeError, ValueError) as exc:
        raise ImproperlyConfigured(
            "The stored Gemini credential could not be decrypted."
        ) from exc
