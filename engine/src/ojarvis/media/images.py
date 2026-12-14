"""Images jointes à une réponse, gardées le temps de l'envoi puis effacées.

Une capture d'écran aujourd'hui ; un graphique du bac à sable ou une page du navigateur
plus tard. Le genre (`kind`) distingue la source, le chemin jusqu'à l'app ou Telegram
reste le même : l'image vit en mémoire, jamais sur le disque, et part dès qu'elle a été
montrée.
"""

from __future__ import annotations

import contextlib
import secrets
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextvars import ContextVar
from dataclasses import dataclass

from ojarvis.core.errors import InvalidInputError

#: Canal du tour en cours. Sur Telegram, montrer l'écran fait sortir l'image de la machine.
delivery_channel: ContextVar[str] = ContextVar("ojarvis_delivery_channel", default="app")
#: Prévenir tout de suite (un message Telegram) pendant que le portail attend sur le PC.
Hint = Callable[[str], Awaitable[None]]
portal_hint: ContextVar[Hint | None] = ContextVar("ojarvis_portal_hint", default=None)

#: Canaux où l'image quitte la machine. L'app, la voix et le shell la gardent ici.
LEAVES_THE_MACHINE = frozenset({"telegram"})

#: Canaux qui affichent une image jointe : la conversation de l'app, une photo sur Telegram.
#: La voix, le terminal, le panneau de Chrome et les automatisations n'en montrent aucune.
SHOWS_IMAGES = frozenset({"app", "telegram"})

#: Au-delà, l'image n'est plus « en cours d'envoi » : on l'oublie, même si personne ne l'a lue.
DEFAULT_TTL_S = 120.0
MAX_BYTES = 4_000_000
MAX_HELD = 12


def leaves_the_machine() -> bool:
    return delivery_channel.get() in LEAVES_THE_MACHINE


@contextlib.contextmanager
def delivering_to(channel: str) -> Iterator[None]:
    """Le canal du tour (ou du plan) en cours, rétabli à la sortie."""
    token = delivery_channel.set(channel)
    try:
        yield
    finally:
        # Un flux abandonné peut être fermé depuis un autre contexte : rien à rétablir.
        with contextlib.suppress(ValueError):
            delivery_channel.reset(token)


async def delivered[T](channel: str, stream: AsyncIterator[T]) -> AsyncIterator[T]:
    """Un flux (la réponse d'un tour) lu avec son canal posé."""
    with delivering_to(channel):
        async for item in stream:
            yield item


@dataclass(frozen=True, slots=True)
class HeldImage:
    """Une image en mémoire : son genre, ses octets, et le mot qui l'accompagne."""

    id: str
    kind: str
    mime: str
    data: bytes
    caption: str
    at: float


class ImageShelf:
    """Étagère éphémère. `get` n'efface pas (l'app peut relire) ; `release` efface tout de suite."""

    def __init__(
        self,
        *,
        ttl_s: float = DEFAULT_TTL_S,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl = ttl_s
        self._clock = clock
        self._items: dict[str, HeldImage] = {}

    def hold(
        self, *, kind: str, data: bytes, mime: str = "image/jpeg", caption: str = ""
    ) -> HeldImage:
        if not data or len(data) > MAX_BYTES:
            raise InvalidInputError("Image trop lourde, ou vide, pour être jointe.")
        self._sweep()
        while len(self._items) >= MAX_HELD:
            oldest = min(self._items.values(), key=lambda item: item.at)
            self._items.pop(oldest.id, None)
        held = HeldImage(
            id=secrets.token_hex(16),
            kind=kind,
            mime=mime,
            data=data,
            caption=caption,
            at=self._clock(),
        )
        self._items[held.id] = held
        return held

    def get(self, image_id: str) -> HeldImage | None:
        self._sweep()
        return self._items.get(image_id)

    def release(self, image_id: str) -> HeldImage | None:
        return self._items.pop(image_id, None)

    def _sweep(self) -> None:
        now = self._clock()
        stale = [key for key, item in self._items.items() if now - item.at > self._ttl]
        for key in stale:
            self._items.pop(key, None)
