"""Valores aleatórios e desafio do PKCE."""

import base64
import hashlib
import secrets


def random_url_safe_text(byte_count: int) -> str:
    """Gera um texto aleatório em base64url sem preenchimento."""
    return _base64_url(secrets.token_bytes(byte_count))


def code_challenge(code_verifier: str) -> str:
    """Deriva o ``code_challenge`` S256 a partir do ``code_verifier``."""
    return _base64_url(hashlib.sha256(code_verifier.encode()).digest())


def _base64_url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()
