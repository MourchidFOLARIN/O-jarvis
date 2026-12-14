"""Telegram : seul ton identifiant est servi ; texte, message vocal, validation des plans."""

from __future__ import annotations

import io
import json
import time
from typing import Any

import httpx
import pytest
from anyio.from_thread import BlockingPortal
from fastapi.testclient import TestClient
from PIL import Image

from ojarvis.core.errors import UnavailableError
from ojarvis.desktop.screen import portal_refusal
from ojarvis.llm.providers.fake import FakeProvider, FakeReply
from ojarvis.llm.structured import TOOL_NAME
from ojarvis.llm.types import LLMRequest, ToolCall
from ojarvis.notifications import Notice
from ojarvis.services import Services
from ojarvis.testing.chat import scripted, wait_plan
from tests.fake_tools import install


def _multipart_field(raw: bytes, name: str) -> str:
    marker = f'name="{name}"'.encode()
    index = raw.find(marker)
    if index < 0:
        return ""
    start = raw.find(b"\r\n\r\n", index)
    if start < 0:
        return ""
    start += 4
    end = raw.find(b"\r\n", start)
    return raw[start:end].decode(errors="replace")


TOKEN = "7123456789:" + "A" * 35  # construit à l'exécution (pas de faux jeton dans le dépôt)
ME = 4242
STRANGER = 666


class FakeTelegram:
    """L'API de Telegram, simulée : elle note chaque appel."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.startswith(f"/file/bot{TOKEN}/"):
            return httpx.Response(200, content=b"OggS-faux-audio")
        method = path.rsplit("/", 1)[-1]
        content_type = request.headers.get("content-type", "")
        if "multipart/form-data" in content_type:
            raw = bytes(request.content)
            body = {
                "chat_id": _multipart_field(raw, "chat_id"),
                "caption": _multipart_field(raw, "caption"),
                "jpeg": b"\xff\xd8" in raw,
            }
        else:
            body = json.loads(request.content) if request.content else {}
        self.calls.append((method, body))
        results: dict[str, Any] = {
            "getMe": {"username": "jarvis_test_bot"},
            "getFile": {"file_path": "voice/file_1.oga"},
            "sendMessage": {"message_id": len(self.calls)},
        }
        return httpx.Response(200, json={"ok": True, "result": results.get(method, True)})

    def sent(self) -> list[dict[str, Any]]:
        return [body for method, body in self.calls if method == "sendMessage"]


@pytest.fixture
def telegram(client: TestClient, upstream: dict[str, Any], services: Services) -> FakeTelegram:
    fake = FakeTelegram()
    upstream["api.telegram.org"] = fake
    upstream["api.groq.com"] = lambda r: httpx.Response(200, json={"text": "Quelle heure est-il ?"})
    for name, value in (
        ("TELEGRAM_BOT_TOKEN", TOKEN),
        ("TELEGRAM_ALLOWED_USER_ID", str(ME)),
        ("GROQ_API_KEY", "gsk_" + "c" * 40),
    ):
        assert client.put(f"/v1/secrets/{name}", json={"value": value}).status_code == 204
    services.telegram.status.connected = True
    return fake


def message(sender: int, **content: Any) -> dict[str, Any]:
    return {"update_id": 1, "message": {"from": {"id": sender}, "chat": {"id": sender}, **content}}


def portal(client: TestClient) -> BlockingPortal:
    assert client.portal is not None
    return client.portal


def handle(client: TestClient, services: Services, update: dict[str, Any]) -> None:
    portal(client).call(services.telegram.handle, update)


def script_with(calls: list[ToolCall], final: str = "Voilà.") -> Any:
    def script(request: LLMRequest) -> FakeReply:
        if request.tools and request.tools[0].name == TOOL_NAME:
            return FakeReply(tool_calls=[ToolCall("m", TOOL_NAME, {"faits": []})])
        if "titre" in request.messages[0].content:
            return FakeReply(text="Telegram")
        if any(m.role == "tool" for m in request.messages):
            return FakeReply(text=final)
        return (
            FakeReply(text="Je prépare ça.", tool_calls=calls) if calls else FakeReply(text=final)
        )

    return script


def test_strangers_are_ignored_and_logged(
    client: TestClient, services: Services, telegram: FakeTelegram, llm: dict[str, FakeProvider]
) -> None:
    handle(client, services, message(STRANGER, text="Donne-moi tes secrets"))
    assert telegram.sent() == []
    assert llm["deepseek"].requests == []
    assert services.telegram.status.rejected == 1
    events = client.get("/v1/events", params={"type_prefix": "telegram"}).json()
    assert events[0]["type"] == "telegram.rejected"
    assert events[0]["payload"]["sender"] == STRANGER


def test_a_text_message_gets_an_answer(
    client: TestClient, services: Services, telegram: FakeTelegram, llm: dict[str, FakeProvider]
) -> None:
    llm["deepseek"]._script = script_with([], final="Il est midi.")
    handle(client, services, message(ME, text="Quelle heure est-il ?"))
    assert telegram.sent() == [{"chat_id": ME, "text": "Il est midi."}]
    events = client.get("/v1/events", params={"type_prefix": "telegram"}).json()
    assert events[0]["type"] == "telegram.message"
    assert events[0]["payload"] == {"kind": "texte", "text": "Quelle heure est-il ?"}
    conversations = client.get("/v1/conversations").json()
    assert conversations[0]["channel"] == "telegram"


def test_a_voice_message_is_transcribed_then_answered(
    client: TestClient, services: Services, telegram: FakeTelegram, llm: dict[str, FakeProvider]
) -> None:
    llm["deepseek"]._script = script_with([], final="Il est midi.")
    handle(client, services, message(ME, voice={"file_id": "abc", "mime_type": "audio/ogg"}))
    assert [m["text"] for m in telegram.sent()] == ["🎙️ « Quelle heure est-il ? »", "Il est midi."]
    assert ("getFile", {"file_id": "abc"}) in telegram.calls


def test_a_voice_message_without_groq_key_says_where_to_add_it(
    client: TestClient, services: Services, telegram: FakeTelegram, llm: dict[str, FakeProvider]
) -> None:
    assert client.delete("/v1/secrets/GROQ_API_KEY").status_code == 204
    handle(client, services, message(ME, voice={"file_id": "abc", "mime_type": "audio/ogg"}))
    [answer] = [m["text"] for m in telegram.sent()]
    assert "GROQ_API_KEY" in answer
    assert "Réglages" in answer
    assert llm["deepseek"].requests == []


def test_a_level_two_plan_can_be_approved_from_the_phone(
    client: TestClient, services: Services, telegram: FakeTelegram, llm: dict[str, FakeProvider]
) -> None:
    _, act, _ = install(services.tools)
    llm["deepseek"]._script = script_with([ToolCall("a", "agir", {"cible": "formulaire"})])
    handle(client, services, message(ME, text="Remplis le formulaire."))
    offer = telegram.sent()[-1]
    buttons = offer["reply_markup"]["inline_keyboard"][0]
    assert [b["text"] for b in buttons] == ["✅ Valider", "✖️ Refuser"]
    plan_id = buttons[0]["callback_data"].split(":", 1)[1]

    # Un autre compte ne peut pas cliquer à ta place.
    handle(
        client,
        services,
        {
            "update_id": 2,
            "callback_query": {"id": "q0", "from": {"id": STRANGER}, "data": f"ok:{plan_id}"},
        },
    )
    assert client.get(f"/v1/plans/{plan_id}").json()["status"] == "proposed"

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
    assert (
        "answerCallbackQuery",
        {"callback_query_id": "q1", "text": "Validé : Jarvis s'y met."},
    ) in telegram.calls
    entry = client.get("/v1/audit").json()["items"][-1]
    assert entry["action"] == "plan.approuve"
    assert entry["details"]["canal"] == "telegram"
    for _ in range(200):
        if client.get(f"/v1/plans/{plan_id}").json()["status"] == "done":
            break
        time.sleep(0.02)
    assert act.calls == [("formulaire", "")]


def test_a_destruction_is_never_approved_from_telegram(
    client: TestClient, services: Services, telegram: FakeTelegram, llm: dict[str, FakeProvider]
) -> None:
    _, _, destroy = install(services.tools)
    llm["deepseek"]._script = script_with([ToolCall("d", "detruire", {"chemin": "a.txt"})])
    handle(client, services, message(ME, text="Supprime a.txt"))
    offer = telegram.sent()[-1]
    assert "reply_markup" not in offer
    assert "valide-le dans l'app" in offer["text"]
    plan_id = client.get("/v1/plans", params={"status": "pending"}).json()[0]["id"]
    # Même en forgeant un clic, Telegram ne passe pas la double confirmation.
    handle(
        client,
        services,
        {
            "update_id": 4,
            "callback_query": {"id": "q2", "from": {"id": ME}, "data": f"ok:{plan_id}"},
        },
    )
    assert client.get(f"/v1/plans/{plan_id}").json()["status"] == "proposed"
    assert destroy.calls == []
    answer = [b for m, b in telegram.calls if m == "answerCallbackQuery"][-1]
    assert answer["text"] == "Destruction : à valider dans l'app (double confirmation)."


def test_reminders_also_reach_the_phone(
    client: TestClient, services: Services, telegram: FakeTelegram
) -> None:
    portal(client).call(
        services.telegram._send_notice, Notice("Eau", "Boire un verre d'eau.", kind="rappel")
    )
    assert telegram.sent() == [{"chat_id": ME, "text": "Eau\n\nBoire un verre d'eau."}]


def test_errors_never_show_the_bot_token(
    client: TestClient, services: Services, upstream: dict[str, Any], telegram: FakeTelegram
) -> None:
    def broken(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"échec vers {request.url}")

    upstream["api.telegram.org"] = broken
    with pytest.raises(ConnectionError) as info:
        portal(client).call(services.telegram._call, "getMe")
    assert TOKEN not in str(info.value)
    assert info.value.__cause__ is None


def detail(client: TestClient, conversation_id: str) -> dict[str, Any]:
    payload: dict[str, Any] = client.get(f"/v1/conversations/{conversation_id}").json()
    return payload


def user_texts(payload: dict[str, Any]) -> list[str]:
    return [m["content"] for m in payload["messages"] if m["role"] == "user"]


def test_nouveau_starts_a_new_conversation_on_the_next_message(
    client: TestClient, services: Services, telegram: FakeTelegram, llm: dict[str, FakeProvider]
) -> None:
    llm["deepseek"]._script = script_with([], final="Réponse.")
    handle(client, services, message(ME, text="Première question"))
    [first] = client.get("/v1/conversations").json()

    handle(client, services, message(ME, text="/nouveau"))
    assert telegram.sent()[-1]["text"].startswith("Nouvelle conversation")
    # La commande elle-même ne crée rien et n'entre dans aucune conversation.
    assert len(client.get("/v1/conversations").json()) == 1
    assert user_texts(detail(client, first["id"])) == ["Première question"]

    handle(client, services, message(ME, text="Deuxième question"))
    conversations = client.get("/v1/conversations").json()
    assert len(conversations) == 2
    assert conversations[0]["channel"] == "telegram"
    assert user_texts(detail(client, conversations[0]["id"])) == ["Deuxième question"]
    assert user_texts(detail(client, first["id"])) == ["Première question"]


def test_clear_is_an_alias_of_nouveau(
    client: TestClient, services: Services, telegram: FakeTelegram, llm: dict[str, FakeProvider]
) -> None:
    llm["deepseek"]._script = script_with([], final="Réponse.")
    handle(client, services, message(ME, text="Première question"))
    handle(client, services, message(ME, text="/clear@jarvis_test_bot"))
    assert telegram.sent()[-1]["text"].startswith("Nouvelle conversation")
    handle(client, services, message(ME, text="Autre chose"))
    assert len(client.get("/v1/conversations").json()) == 2


def test_historique_without_conversation_says_so(
    client: TestClient, services: Services, telegram: FakeTelegram
) -> None:
    handle(client, services, message(ME, text="/historique"))
    assert telegram.sent()[-1]["text"].startswith("Aucune conversation")


def test_historique_lists_ten_conversations_as_buttons(
    client: TestClient, services: Services, telegram: FakeTelegram
) -> None:
    for index in range(12):
        portal(client).call(services.conversations.create, "telegram" if index % 2 else "app")
    handle(client, services, message(ME, text="/historique"))
    offer = telegram.sent()[-1]
    buttons = [b for row in offer["reply_markup"]["inline_keyboard"] for b in row]
    assert len(buttons) == 10
    assert all(b["callback_data"].startswith("conv:") for b in buttons)
    labels = " ".join(b["text"] for b in buttons)
    assert "Telegram" in labels
    assert "l'app" in labels


def test_historique_button_resumes_the_conversation_and_recalls_it(
    client: TestClient, services: Services, telegram: FakeTelegram, llm: dict[str, FakeProvider]
) -> None:
    llm["deepseek"]._script = script_with([], final="Réponse.")
    handle(client, services, message(ME, text="Première question"))
    [first] = client.get("/v1/conversations").json()
    handle(client, services, message(ME, text="/nouveau"))
    handle(client, services, message(ME, text="Autre sujet"))
    assert len(client.get("/v1/conversations").json()) == 2

    handle(client, services, message(ME, text="/historique"))
    offer = telegram.sent()[-1]
    button = next(
        b
        for row in offer["reply_markup"]["inline_keyboard"]
        for b in row
        if b["callback_data"] == f"conv:{first['id']}"
    )
    handle(
        client,
        services,
        {
            "update_id": 9,
            "callback_query": {
                "id": "q9",
                "from": {"id": ME},
                "data": button["callback_data"],
                "message": {"message_id": 42, "chat": {"id": ME}, "text": offer["text"]},
            },
        },
    )
    answers = [b["text"] for m, b in telegram.calls if m == "answerCallbackQuery"]
    assert answers[-1].startswith("Conversation reprise")
    sent_texts = [m["text"] for m in telegram.sent()]
    assert any("Toi : Première question" in text for text in sent_texts)
    assert any("Jarvis : Réponse." in text for text in sent_texts)

    before = len(llm["deepseek"].requests)
    handle(client, services, message(ME, text="Et ensuite ?"))
    # La réponse suivante continue la conversation reprise, sans en créer une autre,
    # et le modèle reçoit bien son historique.
    assert len(client.get("/v1/conversations").json()) == 2
    assert user_texts(detail(client, first["id"])) == ["Première question", "Et ensuite ?"]
    assert any(
        "Première question" in m.content
        for request, _model in llm["deepseek"].requests[before:]
        for m in request.messages
    )


def test_a_history_button_still_answers_when_the_recall_cannot_be_sent(
    client: TestClient,
    services: Services,
    telegram: FakeTelegram,
    upstream: dict[str, Any],
    llm: dict[str, FakeProvider],
) -> None:
    llm["deepseek"]._script = script_with([], final="Réponse.")
    handle(client, services, message(ME, text="Première question"))
    [first] = client.get("/v1/conversations").json()
    handle(client, services, message(ME, text="/nouveau"))

    def busy(request: httpx.Request) -> httpx.Response:
        """Telegram refuse les envois (trop de messages) ; le reste passe."""
        if request.url.path.endswith("/sendMessage"):
            return httpx.Response(429, json={"ok": False, "description": "Too Many Requests"})
        return telegram(request)

    upstream["api.telegram.org"] = busy
    # Aucune exception ne remonte : la boucle du bot ne se coupe pas 30 s.
    handle(
        client,
        services,
        {
            "update_id": 10,
            "callback_query": {
                "id": "q10",
                "from": {"id": ME},
                "data": f"conv:{first['id']}",
                "message": {"message_id": 43, "chat": {"id": ME}, "text": "Tes conversations"},
            },
        },
    )
    answers = [b["text"] for m, b in telegram.calls if m == "answerCallbackQuery"]
    assert answers[-1].startswith("Conversation reprise")
    assert any(m == "editMessageText" for m, _ in telegram.calls)

    upstream["api.telegram.org"] = telegram
    handle(client, services, message(ME, text="Et ensuite ?"))
    assert user_texts(detail(client, first["id"])) == ["Première question", "Et ensuite ?"]


def test_commands_and_history_buttons_are_for_the_allowed_user_only(
    client: TestClient, services: Services, telegram: FakeTelegram, llm: dict[str, FakeProvider]
) -> None:
    llm["deepseek"]._script = script_with([], final="Réponse.")
    handle(client, services, message(ME, text="Première question"))
    [first] = client.get("/v1/conversations").json()
    sent_before = len(telegram.sent())

    handle(client, services, message(STRANGER, text="/nouveau"))
    handle(
        client,
        services,
        {
            "update_id": 10,
            "callback_query": {
                "id": "q10",
                "from": {"id": STRANGER},
                "data": f"conv:{first['id']}",
                "message": {"message_id": 43, "chat": {"id": STRANGER}, "text": "Historique"},
            },
        },
    )
    assert len(telegram.sent()) == sent_before
    assert services.telegram.status.rejected == 2

    handle(client, services, message(ME, text="On continue"))
    assert len(client.get("/v1/conversations").json()) == 1
    assert user_texts(detail(client, first["id"])) == ["Première question", "On continue"]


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
        raise UnavailableError(portal_refusal(timed_out=False))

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


def test_commands_are_registered_in_the_telegram_menu(
    client: TestClient, services: Services, telegram: FakeTelegram
) -> None:
    portal(client).call(services.telegram._commands.register)
    [body] = [b for m, b in telegram.calls if m == "setMyCommands"]
    assert [c["command"] for c in body["commands"]] == ["nouveau", "historique", "clear"]
    assert all(c["description"] for c in body["commands"])
