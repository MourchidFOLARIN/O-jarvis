"""La bibliothèque : les échanges de tes autres conversations, rappelés au modèle quand ta
question en parle. Le Système 1 décide s'il faut y chercher (`ojarvis.systeme1.rappel`) ; le
moteur de contexte garde ce qui passe le seuil, dans son budget.

Un échange est retrouvé par son vecteur, ou par une phrase de sa longue réponse : la meilleure
des deux, comme dans l'Historique (`ojarvis.conversations.phrases.fusionner`). Trouvé par une
phrase, il n'envoie que ta demande et ce passage, avec la phrase d'avant et celle d'après : le
détail arrive au modèle, sans le reste de la réponse.

Mesuré le 14/12/2026 par tools/context_bench.py (le corpus inventé de l'Historique) : avec un
seul vecteur par échange et le seuil de 0,71, la bonne conversation arrivait au modèle 37 fois
sur 43, et le détail demandé 7 fois sur 12 (coupé à 600 caractères, il manquait souvent) ;
ainsi, au seuil de l'Historique (0,74), 41 fois sur 43 et 11 fois sur 12, avec 21 % de texte
en moins.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from ojarvis.conversations.phrases import PhrasesDesReponses, Touche, fusionner
from ojarvis.db.engine import Database
from ojarvis.db.models import ChatMessage, Conversation
from ojarvis.memory.embeddings import Embedder
from ojarvis.memory.phrases import phrases as en_phrases
from ojarvis.memory.vectors import VectorIndex

#: Les demandes lues dans chaque index avant de garder les meilleures, quel que soit `k` :
#: celles de la conversation en cours, souvent sur le même sujet, ne sont écartées qu'après,
#: et ne doivent pas prendre la place des autres.
CANDIDATS = 20
#: Trouvé par une phrase, un échange envoie aussi ses voisines : une de chaque côté.
VOISINES = 1


@dataclass(frozen=True, slots=True)
class Passage:
    """Un échange d'une autre conversation, tel qu'il part au modèle."""

    demande_id: int
    conversation_id: str
    titre: str
    texte: str
    score: float


class Bibliotheque:
    def __init__(
        self, db: Database, embedder: Embedder, echanges: VectorIndex, phrases: PhrasesDesReponses
    ) -> None:
        self._db = db
        self._embedder = embedder
        self._echanges = echanges
        self._phrases = phrases

    async def rappeler(
        self, question: str, *, sauf: str | None = None, k: int = 4
    ) -> list[Passage]:
        """Les `k` échanges les plus proches de la question, les meilleurs d'abord, hors de la
        conversation `sauf` (celle en cours). Rien si le modèle de sens n'est pas prêt."""
        try:
            vecteur = (await self._embedder.embed([question], "query"))[0]
        except Exception:
            return []
        touches = fusionner(
            await self._echanges.search(vecteur, CANDIDATS),
            await self._phrases.chercher(vecteur, CANDIDATS),
        )
        if not touches:
            return []
        return await self._db.run(lambda session: _passages(session, touches, sauf, k))


def _passages(
    session: Session, touches: dict[int, Touche], sauf: str | None, k: int
) -> list[Passage]:
    rows = session.execute(
        select(ChatMessage.id, ChatMessage.conversation_id, ChatMessage.content, Conversation.title)
        .join(Conversation, Conversation.id == ChatMessage.conversation_id)
        .where(ChatMessage.id.in_(list(touches)))
    ).all()
    gardees = sorted((r for r in rows if r[1] != sauf), key=lambda r: -touches[r[0]][0])[:k]
    found: list[Passage] = []
    for demande_id, conversation_id, demande, titre in gardees:
        score, rang = touches[demande_id]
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
        texte = _texte(demande, reponse, rang)
        found.append(Passage(demande_id, str(conversation_id), str(titre), texte, round(score, 4)))
    return found


def _texte(demande: str, reponse: str | None, rang: int | None) -> str:
    """Ta demande et la réponse ; trouvé par une phrase, ce passage seulement, entre « … » là où
    la réponse continue."""
    if reponse is None:
        return demande
    morceaux = en_phrases(reponse) if rang is not None else []
    if rang is not None and 0 <= rang < len(morceaux):
        debut, fin = max(rang - VOISINES, 0), min(rang + VOISINES + 1, len(morceaux))
        avant = "… " if debut > 0 else ""
        apres = " …" if fin < len(morceaux) else ""
        reponse = f"{avant}{' '.join(morceaux[debut:fin])}{apres}"
    return f"Toi : {demande}\nJarvis : {reponse}"
