"""Montrer une capture dans l'app : l'image s'affiche, puis elle est effacée.

Sur Telegram (niveau 2, photo après validation) : `test_telegram.py`.
"""

from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from ojarvis.core.errors import InvalidInputError
from ojarvis.llm.providers.fake import FakeProvider
from ojarvis.llm.types import ToolCall
from ojarvis.media.images import ImageShelf, delivery_channel, portal_hint
from ojarvis.services import Services
from ojarvis.testing.chat import read_sse, scripted, tool_messages
from ojarvis.tools.base import Level
from ojarvis.tools.screen import PORTAL_HINT, ShowScreen, warn_remote_portal
from tests.test_screen_capture import budget_capture


def _png() -> bytes:
    image = Image.new("RGB", (40, 30), (10, 180, 40))
    raw = io.BytesIO()
    image.save(raw, "PNG")
    return raw.getvalue()


def test_an_image_is_forgotten_once_its_send_window_closes() -> None:
    now = [0.0]
    shelf = ImageShelf(ttl_s=10, clock=lambda: now[0])
    held = shelf.hold(kind="ecran", data=b"jpeg-bytes", caption="attention")
    assert shelf.get(held.id) is held
    assert shelf.release(held.id) is held
    assert shelf.get(held.id) is None
    other = shelf.hold(kind="graphique", data=b"png", mime="image/png")
    now[0] = 11
    assert shelf.get(other.id) is None
    with pytest.raises(InvalidInputError, match="trop lourde"):
        shelf.hold(kind="ecran", data=b"x" * (4_000_001))


def test_showing_stays_local_until_the_image_leaves_the_machine() -> None:
    tool = ShowScreen(ImageShelf(), grab=budget_capture)  # type: ignore[arg-type]
    args = tool.parse({})
    assert tool.level_for(args) == Level.LIRE
    token = delivery_channel.set("telegram")
    try:
        assert tool.level_for(args) == Level.AGIR
        assert "Telegram" in tool.describe(args)
        assert "secrets" in tool.describe(args)
    finally:
        delivery_channel.reset(token)
    assert tool.describe(args).startswith("Montrer la capture")


async def test_a_remote_capture_says_the_portal_waits_on_the_pc(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    said: list[str] = []

    async def hint(text: str) -> None:
        said.append(text)

    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    hint_token = portal_hint.set(hint)
    channel = delivery_channel.set("telegram")
    try:
        await warn_remote_portal()
    finally:
        portal_hint.reset(hint_token)
        delivery_channel.reset(channel)
    assert said == [PORTAL_HINT]
    assert "écran du PC" in PORTAL_HINT

    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
    channel = delivery_channel.set("telegram")
    hint_token = portal_hint.set(hint)
    try:
        await warn_remote_portal()
    finally:
        portal_hint.reset(hint_token)
        delivery_channel.reset(channel)
    assert said == [PORTAL_HINT]

    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    channel = delivery_channel.set("app")
    try:
        await warn_remote_portal()
    finally:
        delivery_channel.reset(channel)
    assert said == [PORTAL_HINT]


def test_the_app_shows_the_capture_then_forgets_it(
    client: TestClient,
    services: Services,
    llm: dict[str, FakeProvider],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client.patch("/v1/settings", json={"os_control_enabled": True})

    async def grab() -> bytes:
        return _png()

    monkeypatch.setattr(services.tools.get("montrer_ecran"), "_grab", grab)
    llm["deepseek"]._script = scripted(
        [
            [
                ToolCall(
                    "c",
                    "montrer_ecran",
                    {"masquer": [{"x": 0, "y": 0, "largeur": 0.2, "hauteur": 0.2}]},
                )
            ]
        ],
        "Voici ton écran. Une capture peut montrer des secrets.",
    )
    events = read_sse(client.post("/v1/chat", json={"text": "Montre-moi mon écran"}).text)
    image = next(data for name, data in events if name == "image")
    assert image["kind"] == "ecran"
    assert "secrets" in image["warning"]
    response = client.get(f"/v1/images/{image['id']}")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.content[:2] == b"\xff\xd8"
    # Le modèle voit l'avertissement, jamais les octets de l'image.
    told = tool_messages(llm["deepseek"])
    assert told
    assert "secrets" in told[0]
    assert "recadrage demandé est appliqué" in told[0]
    assert b"\xff\xd8" not in told[0].encode()
    conversation_id = next(data["conversation_id"] for name, data in events if name == "done")
    stored = client.get(f"/v1/conversations/{conversation_id}").json()["messages"]
    assert stored[-1]["meta"]["images"][0]["id"] == image["id"]
    assert client.delete(f"/v1/images/{image['id']}").status_code == 204
    assert client.get(f"/v1/images/{image['id']}").status_code == 404
    assert client.get("/v1/images/pas-un-id").status_code == 404
    assert services.images.get(image["id"]) is None
