"""Montrer l'écran depuis Telegram (#31) : la photo part après validation, puis elle est
effacée ; un refus de GNOME dit où redonner l'accord."""

from __future__ import annotations

import io
import time
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from ojarvis.core.errors import UnavailableError
from ojarvis.desktop.screen import PORTAL_APP_ID, portal_refusal
from ojarvis.llm.providers.fake import FakeProvider
from ojarvis.llm.types import ToolCall
from ojarvis.services import Services
from ojarvis.testing.chat import read_sse, scripted, wait_plan
from tests.test_telegram import (  # noqa: F401 - telegram_fixture : la fixture « telegram »
    ME,
    STRANGER,
    FakeTelegram,
    handle,
    message,
    telegram_fixture,
)


def _screen(services: Services, monkeypatch: pytest.MonkeyPatch, grab: object) -> None:
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    monkeypatch.setattr(services.tools.get("montrer_ecran"), "_grab", grab)


def _photos(telegram: FakeTelegram) -> list[dict[str, Any]]:
    return [body for method, body in telegram.calls if method == "sendPhoto"]


def test_telegram_sends_the_photo_only_after_validation(
    client: TestClient,
    services: Services,
    telegram: FakeTelegram,
    llm: dict[str, FakeProvider],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert client.patch("/v1/settings", json={"os_control_enabled": True}).status_code == 200
    grabs: list[int] = []

    async def grab() -> bytes:
        grabs.append(1)
        image = Image.new("RGB", (40, 30), (10, 180, 40))
        raw = io.BytesIO()
        image.save(raw, "PNG")
        return raw.getvalue()

    _screen(services, monkeypatch, grab)
    llm["deepseek"]._script = scripted([[ToolCall("c", "montrer_ecran", {})]], "Si tu valides.")
    handle(client, services, message(ME, text="Montre-moi mon écran"))
    offer = telegram.sent()[-1]
    assert "Telegram" in offer["text"]
    assert "secrets" in offer["text"]
    plan_id = offer["reply_markup"]["inline_keyboard"][0][0]["callback_data"].split(":", 1)[1]
    plan = client.get(f"/v1/plans/{plan_id}").json()
    assert plan["status"] == "proposed"
    assert plan["max_level"] == 2
    assert grabs == []
    assert _photos(telegram) == []

    # Un autre compte ne déclenche pas l'envoi.
    handle(
        client,
        services,
        {
            "update_id": 2,
            "callback_query": {"id": "q0", "from": {"id": STRANGER}, "data": f"ok:{plan_id}"},
        },
    )
    assert grabs == []

    handle(
        client,
        services,
        {
            "update_id": 3,
            "callback_query": {
                "id": "q1",
                "from": {"id": ME},
                "data": f"ok:{plan_id}",
                "message": {"message_id": 9, "chat": {"id": ME}, "text": offer["text"]},
            },
        },
    )
    assert wait_plan(client, plan_id)["status"] == "done"
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and (not _photos(telegram) or services.images._items):
        time.sleep(0.02)
    [photo] = _photos(telegram)
    assert photo["chat_id"] == str(ME)
    assert photo["jpeg"] is True
    assert "secrets" in photo["caption"]
    assert any("écran du PC" in body.get("text", "") for body in telegram.sent())
    assert services.images._items == {}  # effacée après l'envoi
    assert grabs == [1]


def test_a_gnome_refusal_on_telegram_says_where_to_allow_it(
    client: TestClient,
    services: Services,
    telegram: FakeTelegram,
    llm: dict[str, FakeProvider],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert client.patch("/v1/settings", json={"os_control_enabled": True}).status_code == 200

    async def grab() -> bytes:
        raise UnavailableError(portal_refusal(timed_out=False, refused=PORTAL_APP_ID))

    _screen(services, monkeypatch, grab)
    llm["deepseek"]._script = scripted([[ToolCall("c", "montrer_ecran", {})]])
    handle(client, services, message(ME, text="Envoie-moi l'écran"))
    offer = telegram.sent()[-1]
    plan_id = offer["reply_markup"]["inline_keyboard"][0][0]["callback_data"].split(":", 1)[1]
    handle(
        client,
        services,
        {
            "update_id": 4,
            "callback_query": {
                "id": "q2",
                "from": {"id": ME},
                "data": f"ok:{plan_id}",
                "message": {"message_id": 11, "chat": {"id": ME}, "text": offer["text"]},
            },
        },
    )
    assert wait_plan(client, plan_id)["status"] == "failed"
    deadline = time.monotonic() + 5
    texts = [body.get("text", "") for body in telegram.sent()]
    while time.monotonic() < deadline and not any("DeletePermission" in text for text in texts):
        time.sleep(0.02)
        texts = [body.get("text", "") for body in telegram.sent()]
    refused = next(text for text in texts if "DeletePermission" in text)
    assert "pas par Jarvis" in refused
    assert "ne liste pas" in refused
    assert "io.github.octavebahoun.ojarvis" in refused
    assert _photos(telegram) == []


def test_an_app_conversation_resumed_on_telegram_sends_the_photo(
    client: TestClient,
    services: Services,
    telegram: FakeTelegram,
    llm: dict[str, FakeProvider],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """La conversation est née dans l'app ; la capture est demandée et validée sur le
    téléphone : elle y part en photo. Le canal du plan compte, pas celui de la conversation."""
    assert client.patch("/v1/settings", json={"os_control_enabled": True}).status_code == 200

    async def grab() -> bytes:
        raw = io.BytesIO()
        Image.new("RGB", (40, 30), (10, 180, 40)).save(raw, "PNG")
        return raw.getvalue()

    _screen(services, monkeypatch, grab)
    llm["deepseek"]._script = scripted([], "Bonjour.")
    events = read_sse(client.post("/v1/chat", json={"text": "Bonjour"}).text)
    conversation_id = next(data["conversation_id"] for name, data in events if name == "done")
    resume = {"id": "q5", "from": {"id": ME}, "data": f"conv:{conversation_id}"}
    resume["message"] = {"message_id": 12, "chat": {"id": ME}, "text": "Tes conversations"}
    handle(client, services, {"update_id": 5, "callback_query": resume})

    llm["deepseek"]._script = scripted([[ToolCall("c", "montrer_ecran", {})]], "Si tu valides.")
    handle(client, services, message(ME, text="Montre-moi mon écran"))
    offer = telegram.sent()[-1]
    plan_id = offer["reply_markup"]["inline_keyboard"][0][0]["callback_data"].split(":", 1)[1]
    assert client.get(f"/v1/plans/{plan_id}").json()["conversation_id"] == conversation_id
    approve = {"id": "q6", "from": {"id": ME}, "data": f"ok:{plan_id}"}
    approve["message"] = {"message_id": 13, "chat": {"id": ME}, "text": offer["text"]}
    handle(client, services, {"update_id": 6, "callback_query": approve})
    assert wait_plan(client, plan_id)["status"] == "done"
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and not _photos(telegram):
        time.sleep(0.02)
    [photo] = _photos(telegram)
    assert photo["chat_id"] == str(ME)
    assert services.images._items == {}
