from cryptography.fernet import Fernet

from app.config import settings


def _fernet() -> Fernet:
    if not settings.token_key:
        raise RuntimeError("TOKEN_KEY .env faylida yo‘q")
    return Fernet(settings.token_key.encode())


def enc(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def dec(value: str) -> str:
    return _fernet().decrypt(value.encode()).decode()