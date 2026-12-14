"""Montrer une capture dans l'app : l'image s'affiche, puis elle est effacée.

Sur Telegram (niveau 2, photo après validation) : `test_telegram.py`.
"""

from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from ojarvis.agent.plans import PLAN_TOOL
from ojarvis.core.errors import InvalidInputError
from ojarvis.llm.providers.fake import FakeProvider
from ojarvis.llm.types import ToolCall
from ojarvis.media.images import ImageShelf, delivery_channel, portal_hint
from ojarvis.services import Services
from ojarvis.testing.chat import read_sse, scripted, tool_messages, wait_plan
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


def test_a_plan_made_in_the_app_shows_the_capture_there(
    client: TestClient,
    services: Services,
    llm: dict[str, FakeProvider],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """La conversation est née sur Telegram et continue dans l'app : un plan proposé dans
    l'app montre la capture dans l'app (niveau 1), sans l'envoyer ni échouer."""
    client.patch("/v1/settings", json={"os_control_enabled": True})

    async def grab() -> bytes:
        return _png()

    monkeypatch.setattr(services.tools.get("montrer_ecran"), "_grab", grab)
    assert client.portal is not None
    born = client.portal.call(services.conversations.create, "telegram")
    step = {"outil": "montrer_ecran", "arguments": {}, "pourquoi": "Tu veux voir ton écran."}
    llm["deepseek"]._script = scripted(
        [[ToolCall("p", PLAN_TOOL, {"titre": "Montrer l'écran", "etapes": [step]})]],
        "Je te montre ton écran.",
    )
    events = read_sse(
        client.post(
            "/v1/chat", json={"text": "Montre-moi l'écran", "conversation_id": born.id}
        ).text
    )
    [plan_id] = next(data["plans"] for name, data in events if name == "done")
    plan = wait_plan(client, plan_id)
    assert plan["status"] == "done", plan["steps"][0].get("error")
    stored = client.get(f"/v1/conversations/{born.id}").json()["messages"]
    [shown] = stored[-1]["meta"]["images"]
    assert services.images.get(shown["id"]) is not None


def test_the_capture_is_offered_only_where_an_image_shows(services: Services) -> None:
    def offered(channel: str) -> bool:
        specs = services.tools.specs(max_level=Level.DETRUIRE, channel=channel)
        return "montrer_ecran" in {spec.name for spec in specs}

    assert offered("app")
    assert offered("telegram")
    assert not any(offered(c) for c in ("voice", "shell", "chrome", "automation"))


def test_by_voice_jarvis_does_not_pretend_to_show_the_screen(
    client: TestClient,
    services: Services,
    llm: dict[str, FakeProvider],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client.patch("/v1/settings", json={"os_control_enabled": True})
    grabs: list[int] = []

    async def grab() -> bytes:
        grabs.append(1)
        return _png()

    monkeypatch.setattr(services.tools.get("montrer_ecran"), "_grab", grab)
    llm["deepseek"]._script = scripted([[ToolCall("c", "montrer_ecran", {})]], "D'accord.")
    asked = {"text": "Montre-moi l'écran", "channel": "voice"}
    events = read_sse(client.post("/v1/chat", json=asked).text)
    assert not [data for name, data in events if name == "image"]
    assert grabs == []
    [told] = tool_messages(llm["deepseek"])
    assert "ne s'affiche pas" in told
    first, _ = llm["deepseek"].requests[0]
    assert "montrer_ecran" not in {tool.name for tool in first.tools or []}
