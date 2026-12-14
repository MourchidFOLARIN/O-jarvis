"""La recherche de l'Historique : par les mots et par le sens, fusionnés par conversation.

- **Les mots** : tous les mots tapés (de 3 lettres et plus) dans un même message.
- **Le sens** : la recherche comparée à chaque échange, et à chaque phrase des longues
  réponses (`ojarvis.conversations.phrases`). Une conversation garde son meilleur passage,
  s'il passe le seuil mesuré pour le modèle (`Calibration.history_floor`).

Les conversations trouvées sont rangées par pertinence ; leur aperçu est le passage trouvé.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ojarvis.conversations.phrases import Touche, fusionner, phrase
from ojarvis.conversations.store import ConversationRecord, ConversationStore
from ojarvis.core.logs import get_logger
from ojarvis.core.text import plain_text
from ojarvis.db.engine import Database
from ojarvis.db.models import ChatMessage, Conversation
from ojarvis.memory.calibration import calibration
from ojarvis.memory.embeddings import Embedder
from ojarvis.memory.store import fts_query

log = get_logger(__name__)

Via = Literal["sens", "mots", "les deux"]
#: Trouvée par les mots, une conversation passe juste au-dessus du seuil du sens : devant une
#: ressemblance faible, derrière une forte. Trouvée des deux façons, elle gagne ce bonus.
BONUS_MOTS = 0.02
#: Plus courte, une recherche ne passe pas par le sens : deux lettres ne disent rien.
MIN_SENS = 3
APERCU = 160
#: Les messages lus au plus pour les mots, les mieux classés d'abord.
_MAX_MOTS = 500

#: Une conversation retenue : son score, comment elle a été trouvée, et son aperçu.
Retenue = tuple[float, Via, str]


@dataclass(frozen=True, slots=True)
class Trouvaille:
    conversation: ConversationRecord
    score: float
    via: Via


@dataclass(slots=True)
class Piste:
    """Ce que la recherche sait d'une conversation : son meilleur passage par le sens, et son
    extrait par les mots."""

    sens: float = 0.0
    passage: str = ""
    extrait: str | None = None


def classer(pistes: dict[str, Piste], seuil: float) -> dict[str, Retenue]:
    """Les conversations retenues. Pour les mots, l'aperçu est l'extrait : on y voit ce qu'on
    a tapé."""
    retenues: dict[str, Retenue] = {}
    for conversation_id, piste in pistes.items():
        par_le_sens = piste.sens >= seuil
        if piste.extrait is not None:
            score = (piste.sens if par_le_sens else seuil) + BONUS_MOTS
            via: Via = "les deux" if par_le_sens else "mots"
            retenues[conversation_id] = (score, via, piste.extrait)
        elif par_le_sens:
            retenues[conversation_id] = (piste.sens, "sens", piste.passage)
    return retenues


class HistorySearch:
    def __init__(self, db: Database, embedder: Embedder, conversations: ConversationStore) -> None:
        self._db = db
        self._embedder = embedder
        self._conversations = conversations
        self.seuil = calibration(embedder.model_id).history_floor

    async def chercher(
        self, query: str, *, limit: int = 50, before: datetime | None = None
    ) -> list[Trouvaille]:
        pistes: dict[str, Piste] = {}
        await self._par_les_mots(query, pistes)
        if len(query.strip()) >= MIN_SENS:
            await self._par_le_sens(query, limit, pistes)
        retenues = classer(pistes, self.seuil)
        if not retenues:
            return []
        return await self._db.run(lambda session: _charger(session, retenues, limit, before))

    async def _par_les_mots(self, query: str, pistes: dict[str, Piste]) -> None:
        match = fts_query(query, tous=True)
        if match is None:
            return

        def read(session: Session) -> list[tuple[str, str]]:
            rows = session.execute(
                text(
                    "SELECT m.conversation_id, snippet(messages_fts, 0, '', '', '…', 16) "
                    "FROM messages_fts JOIN messages m ON m.id = messages_fts.rowid "
                    "WHERE messages_fts MATCH :q ORDER BY rank LIMIT :n"
                ),
                {"q": match, "n": _MAX_MOTS},
            ).all()
            return [(str(r[0]), str(r[1])) for r in rows]

        for conversation_id, extrait in await self._db.run(read):
            piste = pistes.setdefault(conversation_id, Piste())
            if piste.extrait is None:  # le message le mieux classé de la conversation
                piste.extrait = extrait

    async def _par_le_sens(self, query: str, limit: int, pistes: dict[str, Piste]) -> None:
        try:
            vecteur = (await self._embedder.embed([query], "query"))[0]
        except Exception:
            log.warning("history_vector_search_unavailable")
            return
        k = max(limit, 20)
        touches = fusionner(
            await self._conversations.index.search(vecteur, k * 3),
            await self._conversations.phrases.chercher(vecteur, k),
        )
        retenues = {d: t for d, t in touches.items() if t[0] >= self.seuil}
        if not retenues:
            return
        passages = await self._db.run(lambda session: _passages(session, retenues))
        for conversation_id, score, passage in passages:
            piste = pistes.setdefault(conversation_id, Piste())
            if score > piste.sens:
                piste.sens, piste.passage = score, passage


def _passages(session: Session, touches: dict[int, Touche]) -> list[tuple[str, float, str]]:
    """Pour chaque demande trouvée : sa conversation, son score, et le passage à montrer (la
    phrase de la réponse qui ressemble, sinon ta demande)."""
    found: list[tuple[str, float, str]] = []
    rows = session.execute(
        select(ChatMessage.id, ChatMessage.conversation_id, ChatMessage.content).where(
            ChatMessage.id.in_(list(touches))
        )
    ).all()
    for demande_id, conversation_id, demande in rows:
        score, rang = touches[demande_id]
        passage = demande
        if rang is not None:
            reponse = session.scalar(
                select(ChatMessage.content)
                .where(
                    ChatMessage.conversation_id == conversation_id,
                    ChatMessage.id > demande_id,
                    ChatMessage.role == "assistant",
                )
                .order_by(ChatMessage.id)
                .limit(1)
            )
            passage = phrase(reponse or "", rang) or demande
        found.append((str(conversation_id), score, passage))
    return found


def _charger(
    session: Session, retenues: dict[str, Retenue], limit: int, before: datetime | None
) -> list[Trouvaille]:
    stmt = select(Conversation).where(
        Conversation.id.in_(list(retenues)), Conversation.archived.is_(False)
    )
    if before is not None:
        stmt = stmt.where(Conversation.updated_at < before)
    conversations = list(session.scalars(stmt))
    comptes = {
        str(conversation_id): int(n)
        for conversation_id, n in session.execute(
            select(ChatMessage.conversation_id, func.count())
            .where(ChatMessage.conversation_id.in_([c.id for c in conversations]))
            .group_by(ChatMessage.conversation_id)
        ).all()
    }
    found: list[Trouvaille] = []
    for c in conversations:
        score, via, apercu = retenues[c.id]
        record = ConversationRecord(
            c.id,
            c.title,
            c.channel,
            c.created_at,
            c.updated_at,
            comptes.get(c.id, 0),
            plain_text(apercu)[:APERCU],
        )
        found.append(Trouvaille(record, round(score, 4), via))
    found.sort(key=lambda t: (-t.score, -t.conversation.updated_at.timestamp()))
    return found[:limit]
