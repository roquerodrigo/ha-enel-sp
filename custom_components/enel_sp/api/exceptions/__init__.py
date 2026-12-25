"""Classes de exceção do cliente da API do enel_sp."""

from .api_client_authentication_error import (
    EnelSpApiClientAuthenticationError,
)
from .api_client_communication_error import (
    EnelSpApiClientCommunicationError,
)
from .api_client_error import EnelSpApiClientError
from .api_client_token_rejected_error import EnelSpApiClientTokenRejectedError

__all__ = [
    "EnelSpApiClientAuthenticationError",
    "EnelSpApiClientCommunicationError",
    "EnelSpApiClientError",
    "EnelSpApiClientTokenRejectedError",
]
