"""Recusa de um token da sessão."""

from .api_client_error import EnelSpApiClientError


class EnelSpApiClientTokenRejectedError(EnelSpApiClientError):
    """O servidor respondeu recusando o token enviado, ou sem entregar um novo."""
