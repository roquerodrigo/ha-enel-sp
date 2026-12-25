"""O que as contas dizem de um mês de uma série."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from datetime import datetime


@dataclass(frozen=True, slots=True)
class EnelSpBilledMonth:
    """Quanto o mês acrescenta à soma, e o estado que a série mostra nele."""

    start: datetime
    value: float
    state: float | None
