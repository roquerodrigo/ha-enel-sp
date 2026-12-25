"""Recusa de um token da sessão."""

from .api_client_error import EnelSpApiClientError


class EnelSpApiClientTokenRejectedError(EnelSpApiClientError):
    """O servidor respondeu que não aceita mais o token enviado."""
