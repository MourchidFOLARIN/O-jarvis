"""Les longues réponses de Jarvis, phrase par phrase, pour les retrouver dans l'Historique.

Un seul vecteur pour un long échange ne ressemble à aucun de ses détails. Le 13/12/2026, sur
le banc de l'Historique (tools/history_bench.py, 27 conversations et 57 questions inventées),
la bonne conversation sortait en tête 39 fois sur 43 avec un vecteur par échange, et 42 fois
avec en plus un vecteur par phrase des longues réponses, ta demande devant chaque phrase. Un
échange court garde son seul vecteur d'échange (`ConversationStore.index`) : c'est le même
texte.
"""

from __future__ import annotations

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from ojarvis.core.logs import get_logger
from ojarvis.db.engine import Database
from ojarvis.db.models import ChatMessage
from ojarvis.events.bus import Event
from ojarvis.memory.embeddings import Embedder, Vectors
from ojarvis.memory.phrases import PhraseIndex, phrases

log = get_logger(__name__)

#: Une longue réponse et la demande juste avant elle : (id de la demande, demande, réponse).
Echange = tuple[int, str, str]
#: Une demande trouvée par le sens : son score, et le rang de la phrase de la réponse qui
#: ressemble (None : c'est l'échange entier).
Touche = tuple[float, int | None]


def fusionner(
    echanges: list[tuple[int, float]], par_phrase: list[tuple[int, int, float]]
) -> dict[int, Touche]:
    """Pour chaque demande, sa meilleure ressemblance : l'échange entier (`(id, score)`, de
    `ConversationStore.index`) ou une phrase de sa réponse (`(id, rang, score)`, de
    `PhrasesDesReponses.chercher`). La même règle pour l'Historique et pour le contexte."""
    touches: dict[int, Touche] = {demande_id: (score, None) for demande_id, score in echanges}
    for demande_id, rang, score in par_phrase:
        if demande_id not in touches or score > touches[demande_id][0]:
            touches[demande_id] = (score, rang)
    return touches


def phrase(reponse: str, rang: int) -> str | None:
    """La phrase de ce rang dans une longue réponse : l'extrait montré dans l'Historique."""
    morceaux = phrases(reponse)
    return morceaux[rang] if 0 <= rang < len(morceaux) else None


class PhrasesDesReponses:
    """Les vecteurs des phrases des longues réponses, rangés sous l'id de ta demande."""

    def __init__(self, db: Database, embedder: Embedder) -> None:
        self._db = db
        self._embedder = embedder
        self.index = PhraseIndex(db, embedder.model_id, embedder.dim, owner_type="message_phrase")

    async def ensure(self) -> None:
        await self.index.ensure()

    async def indexer(self, demande_id: int, demande: str, reponse: str) -> bool:
        """Refait les vecteurs des phrases d'une réponse (aucun si elle est courte). Faux si
        le modèle de sens n'est pas prêt."""
        pret = True

        async def lire(morceaux: list[str]) -> Vectors | None:
            nonlocal pret
            vecteurs = []
            try:
                # Une phrase à la fois : un message envoyé entre-temps n'attend pas la fin.
                for morceau in morceaux:
                    lu = await self._embedder.embed([f"{demande}\n{morceau}"], "passage")
                    vecteurs.append(lu[0])
            except Exception:
                log.warning("answer_phrase_embedding_unavailable")
                pret = False
                return None
            return np.asarray(np.stack(vecteurs), dtype=np.float32)

        await self.index.indexer(demande_id, reponse, lire)
        return pret

    async def oublier(self, message_ids: list[int]) -> None:
        """Les phrases rangées sous ces messages (une conversation effacée)."""
        await self.index.oublier(message_ids)

    async def chercher(self, vecteur: Vectors, k: int) -> list[tuple[int, int, float]]:
        """Les demandes dont une phrase de la réponse est proche : (demande, rang, score)."""
        return await self.index.chercher_phrases(vecteur, k)

    async def completer(self) -> int:
        """Les longues réponses sans phrases pour ce modèle (d'avant la recherche par phrase,
        ou d'avant un changement de modèle) les reçoivent, des plus récentes aux plus
        anciennes. Rend leur nombre ; s'arrête si le modèle n'est pas prêt (la suite se fera
        au prochain démarrage)."""
        echanges = await self._db.run(_longs_echanges)
        faites = await self.index.indexes([demande_id for demande_id, _, _ in echanges])
        done = 0
        for demande_id, demande, reponse in echanges:
            if demande_id in faites:
                continue
            if not await self.indexer(demande_id, demande, reponse):
                break
            done += 1
        return done

    async def on_completed(self, event: Event) -> None:
        """Abonné au bus (`chat.completed`) : la réponse qui vient d'arriver, si elle est
        longue. Le bus lance chaque abonné à part : le titre et l'apprentissage n'attendent pas."""
        reponse_id = event.payload.get("message_id")
        if not isinstance(reponse_id, int):
            return
        echange = await self._db.run(lambda session: _echange(session, reponse_id))
        if echange is not None:
            await self.indexer(*echange)


def _echange(session: Session, reponse_id: int) -> Echange | None:
    """La réponse `reponse_id`, si elle est longue, et ta demande juste avant elle."""
    reponse = session.get(ChatMessage, reponse_id)
    if reponse is None or reponse.role != "assistant" or not phrases(reponse.content):
        return None
    avant = session.scalar(
        select(ChatMessage)
        .where(
            ChatMessage.conversation_id == reponse.conversation_id,
            ChatMessage.id < reponse.id,
        )
        .order_by(ChatMessage.id.desc())
        .limit(1)
    )
    if avant is None or avant.role != "user":
        return None
    return avant.id, avant.content, reponse.content


def _longs_echanges(session: Session) -> list[Echange]:
    """Chaque longue réponse réussie qui suit une de tes demandes, des plus récentes aux plus
    anciennes."""
    rows = session.execute(
        select(
            ChatMessage.id,
            ChatMessage.conversation_id,
            ChatMessage.role,
            ChatMessage.content,
            ChatMessage.status,
        ).order_by(ChatMessage.conversation_id, ChatMessage.id)
    ).all()
    found: list[Echange] = []
    demande: tuple[str, int, str] | None = None
    for message_id, conversation_id, role, contenu, status in rows:
        precedente, demande = demande, None
        if role == "user":
            demande = (conversation_id, message_id, contenu)
        elif (
            precedente is not None
            and precedente[0] == conversation_id
            and role == "assistant"
            and status == "ok"
            and phrases(contenu)
        ):
            found.append((precedente[1], precedente[2], contenu))
    return sorted(found, key=lambda echange: -echange[0])
