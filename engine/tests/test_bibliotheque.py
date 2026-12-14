"""La bibliothèque : un détail d'une longue réponse arrive au modèle, sans le reste."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from ojarvis.context.engine import ContextEngine
from ojarvis.conversations.store import ConversationStore
from ojarvis.db.engine import Database
from ojarvis.db.migrate import upgrade_to_head
from ojarvis.events.bus import EventBus
from ojarvis.memory.embeddings import HashEmbedder, Kind, Vectors
from ojarvis.memory.store import MemoryStore

MOTS = ("poulet", "four", "cuisson", "reposer", "Pixel")
DEMANDE = "Comment cuire un poulet entier ?"
PHRASES = (
    "Voici comment faire, pas à pas.",
    "Préchauffe le four à 200 degrés pendant dix minutes.",
    "Compte une heure de cuisson pour un kilo et demi.",
    "Laisse-le reposer dix minutes sous une feuille d'aluminium.",
    "La chair reste ainsi bien juteuse.",
    "Bon appétit à toi !",
)
REPONSE = " ".join(PHRASES)


class MotsCles:
    """Un modèle de sens jouet : chaque mot de `MOTS` est un axe. La demande est devant chaque
    phrase, donc le score d'une phrase et celui de l'échange entier se calculent à la main."""

    model_id = "mots_cles"
    dim = len(MOTS)
    status = "prêt"

    async def embed(self, texts: list[str], kind: Kind) -> Vectors:
        return np.array([[float(m in t) for m in MOTS] for t in texts], np.float32)


@pytest.fixture
def db(tmp_path: Path) -> Database:
    upgrade_to_head(tmp_path / "b.db")
    return Database(tmp_path / "b.db")


@pytest.fixture
async def conversations(db: Database) -> ConversationStore:
    store = ConversationStore(db, MotsCles())
    await store.start()
    return store


async def echange(conversations: ConversationStore, demande: str, reponse: str) -> str:
    """Un échange rangé comme après un vrai tour : son vecteur, et ses phrases s'il est long."""
    conversation = await conversations.create("app", "Rôti du dimanche")
    user = await conversations.add_message(conversation.id, "user", demande)
    reply = await conversations.add_message(conversation.id, "assistant", reponse)
    await conversations.index_exchange(user, reply)
    await conversations.phrases.indexer(user.id, demande, reponse)
    return conversation.id


async def test_a_detail_comes_back_with_its_neighbours_only(
    conversations: ConversationStore,
) -> None:
    await echange(conversations, DEMANDE, REPONSE)
    # L'échange entier : 1/(1×2) = 0,5. La phrase « reposer », demande devant : 1/√2.
    [passage] = await conversations.bibliotheque.rappeler("combien de temps le laisser reposer ?")
    assert passage.score == pytest.approx(0.7071, abs=1e-3)
    assert passage.titre == "Rôti du dimanche"
    assert passage.texte == f"Toi : {DEMANDE}\nJarvis : … {' '.join(PHRASES[2:5])} …"


async def test_the_first_phrase_has_no_ellipsis_before_it(
    conversations: ConversationStore,
) -> None:
    premiere = "Pixel en voudra sûrement un morceau."
    await echange(conversations, DEMANDE, f"{premiere} {REPONSE}")
    # Seule la première phrase parle de Pixel : 1/√2, devant l'échange entier (1/√5).
    [passage] = await conversations.bibliotheque.rappeler("Pixel")
    assert passage.texte == f"Toi : {DEMANDE}\nJarvis : {premiere} {PHRASES[0]} …"


async def test_an_exchange_found_as_a_whole_is_sent_whole(
    conversations: ConversationStore,
) -> None:
    await echange(conversations, DEMANDE, REPONSE)
    [passage] = await conversations.bibliotheque.rappeler("poulet au four : cuisson, reposer")
    assert passage.score == pytest.approx(1.0, abs=1e-3)
    assert passage.texte == f"Toi : {DEMANDE}\nJarvis : {REPONSE}"


async def test_the_current_conversation_does_not_crowd_out_the_others(
    conversations: ConversationStore,
) -> None:
    ancienne = await echange(conversations, "Que mange Pixel ?", "Du poulet, comme toujours.")
    en_cours = await conversations.create("app")
    for _ in range(3):  # plus proches que l'ancienne, mais dans la conversation en cours
        user = await conversations.add_message(en_cours.id, "user", "Pixel ?")
        reply = await conversations.add_message(en_cours.id, "assistant", "Pixel !")
        await conversations.index_exchange(user, reply)
    found = await conversations.bibliotheque.rappeler("Pixel", sauf=en_cours.id, k=1)
    assert [p.conversation_id for p in found] == [ancienne]


async def test_the_context_sends_the_passage_and_keeps_the_history_threshold(
    db: Database, conversations: ConversationStore
) -> None:
    memory = MemoryStore(db, HashEmbedder(), EventBus())
    await memory.start()
    await echange(conversations, DEMANDE, REPONSE)
    # Un modèle sans mesure : seuil de l'Historique 0,6 (l'ancien seuil du rappel : 0,52).
    engine = ContextEngine(memory, conversations, embedder_id=MotsCles.model_id)
    en_cours = await conversations.create("app")

    async def construire(texte: str) -> tuple[str, list[str]]:
        built = await engine.build(
            conversation_id=en_cours.id, user_text=texte, channel="app", history=[]
        )
        rappels = [item.reason for item in built.items if item.kind == "souvenir"]
        return built.messages[0].content, rappels

    systeme, rappels = await construire("combien de temps le laisser reposer ?")
    assert rappels == ["pertinent"]
    assert "Laisse-le reposer dix minutes" in systeme
    assert "Préchauffe le four" not in systeme
    # L'échange entier à 2/(2×√3) ≈ 0,58 : gardé avant, sous le seuil de l'Historique.
    systeme, rappels = await construire("four, reposer, Pixel")
    assert rappels == ["trop peu pertinent"]
    assert "Rôti du dimanche" not in systeme


async def test_nothing_comes_back_while_the_model_is_not_ready(db: Database) -> None:
    class PasPret(MotsCles):
        async def embed(self, texts: list[str], kind: Kind) -> Vectors:
            raise RuntimeError("modèle en cours de téléchargement")

    store = ConversationStore(db, PasPret())
    await store.start()
    assert await store.bibliotheque.rappeler("combien de temps le laisser reposer ?") == []
