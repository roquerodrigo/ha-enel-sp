"""Tokens que o provedor de identidade entrega."""

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class EnelSpUserTokens:
    """Tokens do cliente, vindos do login ou de uma renovação."""

    id_token: str | None = field(repr=False)
    refresh_token: str | None = field(repr=False)
