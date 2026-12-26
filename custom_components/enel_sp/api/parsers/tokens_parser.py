"""Parsers dos tokens da Enel."""

import base64
from collections.abc import Mapping

from ..exceptions import EnelSpApiClientError
from ..token_claims import EnelSpTokenClaims
from ..user_tokens import EnelSpUserTokens
from .json_values import parse_json, parse_json_object, read_number, read_text


def parse_user_tokens(text: str) -> EnelSpUserTokens:
    """
    Lê a resposta de ``tokenUid/Get`` e de ``refreshTokenUid/Get``.

    Um JSON de outra forma é uma resposta sem tokens, como o erro do OAuth.
    """
    answer = parse_json(text, "the user tokens")
    tokens = answer if isinstance(answer, Mapping) else {}
    return EnelSpUserTokens(
        id_token=read_text(tokens.get("id_token")) or None,
        refresh_token=read_text(tokens.get("refresh_token")) or None,
    )


def parse_services_token(text: str) -> str:
    """Lê o ``enel-jwt-token`` da resposta de ``exp-autenticar-aux-pro``."""
    token = read_text(parse_json_object(text, "the services token").get("access_token"))
    if not token:
        msg = "Failed to open the services session: no access_token"
        raise EnelSpApiClientError(msg)
    return token


def parse_token_claims(token: str) -> EnelSpTokenClaims:
    """
    Lê as claims de um JWT sem validar a assinatura.

    A assinatura é problema de quem recebe o token; o cliente só precisa saber de
    quem ele é e quando expira.
    """
    try:
        payload = token.split(".")[1]
        decoded = base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)).decode()
    except IndexError, ValueError:
        msg = "Failed to read a token: it is not a JWT"
        raise EnelSpApiClientError(msg) from None
    claims = parse_json_object(decoded, "a token")
    return EnelSpTokenClaims(
        subject=read_text(claims.get("sub")) or None,
        expires_at=read_number(claims.get("exp")),
    )
