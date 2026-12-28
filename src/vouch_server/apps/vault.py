"""Sandbox credentials exist in plaintext only at the app boundary."""

import base64
import hashlib
import secrets

from cryptography.fernet import Fernet, InvalidToken

from vouch_server.core.errors import VouchError
from vouch_server.core.settings import Settings


def _cipher(settings: Settings) -> Fernet:
    if not settings.secret_key:
        raise VouchError(503, "VAULT_UNAVAILABLE", "Set up the app key before connecting apps")
    key = hashlib.sha256(settings.secret_key.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def issue(settings: Settings) -> str:
    return _cipher(settings).encrypt(secrets.token_urlsafe().encode()).decode()


def unlock(settings: Settings, ciphertext: str) -> str:
    try:
        return _cipher(settings).decrypt(ciphertext.encode()).decode()
    except InvalidToken:
        raise VouchError(403, "APP_ACCESS_LOST", "Reconnect this app to continue") from None
