"""Conversations et messages, et leurs vecteurs pour les retrouver par le sens.

La recherche de l'Historique est dans `ojarvis.conversations.search` ; les anciens échanges
rappelés au modèle (le contexte), dans `ojarvis.conversations.bibliotheque`."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ojarvis.conversations.bibliotheque import Bibliotheque
from ojarvis.conversations.phrases import PhrasesDesReponses
from ojarvis.core.clock import utc_now
from ojarvis.core.errors import InvalidInputError, NotFoundError
from ojarvis.core.logs import get_logger
from ojarvis.core.text import plain_text
from ojarvis.db.engine import Database
from ojarvis.db.models import ChatMessage, Conversation, Embedding
from ojarvis.memory.embeddings import Embedder
from ojarvis.memory.vectors import VectorIndex

log = get_logger(__name__)

DEFAULT_TITLE = "Nouvelle conversation"


@dataclass(frozen=True, slots=True)
class ConversationRecord:
    id: str
    title: str
    channel: str
    created_at: datetime
    updated_at: datetime
    message_count: int = 0
    preview: str = ""


@dataclass(frozen=True, slots=True)
class MessageRecord:
    id: int
    conversation_id: str
    role: str
    content: str
    status: str
    created_at: datetime
    provider: str | None = None
    model: str | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None
    cost_usd: float | None = None
    latency_ms: float | None = None
    trace_id: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def of(cls, m: ChatMessage) -> MessageRecord:
        return cls(
            id=m.id,
            conversation_id=m.conversation_id,
            role=m.role,
            content=m.content,
            status=m.status,
            created_at=m.created_at,
            provider=m.provider,
            model=m.model,
            tokens_in=m.tokens_in,
            tokens_out=m.tokens_out,
            cost_usd=m.cost_usd,
            latency_ms=m.latency_ms,
            trace_id=m.trace_id,
            meta=dict(m.meta or {}),
        )


class ConversationStore:
    def __init__(self, db: Database, embedder: Embedder) -> None:
        self._db = db
        self._embedder = embedder
        self.index = VectorIndex(db, "message", embedder.model_id, embedder.dim)
        #: Tes demandes seules (sans les réponses, qui varient) : pour repérer ce qui revient.
        self.requests = VectorIndex(db, "requete", embedder.model_id, embedder.dim)
        #: Les phrases des longues réponses, pour retrouver une conversation par un détail.
        self.phrases = PhrasesDesReponses(db, embedder)
        #: Les échanges rappelés au modèle quand ta question en parle (le contexte).
        self.bibliotheque = Bibliotheque(db, embedder, self.index, self.phrases)

    async def start(self) -> None:
        await self.index.ensure()
        await self.requests.ensure()
        await self.phrases.ensure()

    async def create(self, channel: str = "app", title: str = DEFAULT_TITLE) -> ConversationRecord:
        now = utc_now()
        conversation_id = uuid.uuid4().hex

        def insert(session: Session) -> ConversationRecord:
            session.add(
                Conversation(
                    id=conversation_id, title=title, channel=channel, created_at=now, updated_at=now
                )
            )
            return ConversationRecord(conversation_id, title, channel, now, now)

        return await self._db.run(insert)

    async def get(self, conversation_id: str) -> ConversationRecord:
        def read(session: Session) -> ConversationRecord:
            c = session.get(Conversation, conversation_id)
            if c is None:
                raise NotFoundError("Conversation introuvable.")
            count = session.scalar(
                select(func.count()).where(ChatMessage.conversation_id == conversation_id)
            )
            return ConversationRecord(
                c.id, c.title, c.channel, c.created_at, c.updated_at, int(count or 0)
            )

        return await self._db.run(read)

    async def recent(
        self, *, limit: int = 50, before: datetime | None = None
    ) -> list[ConversationRecord]:
        def read(session: Session) -> list[ConversationRecord]:
            stmt = select(Conversation).where(Conversation.archived.is_(False))
            if before is not None:
                stmt = stmt.where(Conversation.updated_at < before)
            conversations = list(
                session.scalars(stmt.order_by(Conversation.updated_at.desc()).limit(limit))
            )
            result: list[ConversationRecord] = []
            for c in conversations:
                count = session.scalar(
                    select(func.count()).where(ChatMessage.conversation_id == c.id)
                )
                last = session.scalar(
                    select(ChatMessage.content)
                    .where(ChatMessage.conversation_id == c.id)
                    .order_by(ChatMessage.id.desc())
                    .limit(1)
                )
                result.append(
                    ConversationRecord(
                        c.id,
                        c.title,
                        c.channel,
                        c.created_at,
                        c.updated_at,
                        int(count or 0),
                        plain_text(last or "")[:160],
                    )
                )
            return result

        return await self._db.run(read)

    async def rename(self, conversation_id: str, title: str) -> ConversationRecord:
        cleaned = " ".join(title.split())[:200]
        if not cleaned:
            raise InvalidInputError("Le titre ne peut pas être vide.")

        def write(session: Session) -> None:
            c = session.get(Conversation, conversation_id)
            if c is None:
                raise NotFoundError("Conversation introuvable.")
            c.title = cleaned

        await self._db.run(write)
        return await self.get(conversation_id)

    async def delete(self, conversation_id: str) -> None:
        def remove(session: Session) -> list[int]:
            c = session.get(Conversation, conversation_id)
            if c is None:
                raise NotFoundError("Conversation introuvable.")
            ids = list(
                session.scalars(
                    select(ChatMessage.id).where(ChatMessage.conversation_id == conversation_id)
                )
            )
            session.execute(
                delete(ChatMessage).where(ChatMessage.conversation_id == conversation_id)
            )
            session.delete(c)
            return ids

        message_ids = await self._db.run(remove)
        await self.index.delete(message_ids)
        await self.requests.delete(message_ids)
        await self.phrases.oublier(message_ids)

    async def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        *,
        status: str = "ok",
        meta: dict[str, Any] | None = None,
    ) -> MessageRecord:
        now = utc_now()

        def insert(session: Session) -> MessageRecord:
            c = session.get(Conversation, conversation_id)
            if c is None:
                raise NotFoundError("Conversation introuvable.")
            message = ChatMessage(
                conversation_id=conversation_id,
                role=role,
                content=content,
                status=status,
                created_at=now,
                meta=meta or {},
            )
            session.add(message)
            c.updated_at = now
            session.flush()
            return MessageRecord.of(message)

        return await self._db.run(insert)

    async def finish_message(
        self,
        message_id: int,
        *,
        content: str,
        status: str = "ok",
        provider: str | None = None,
        model: str | None = None,
        tokens_in: int | None = None,
        tokens_out: int | None = None,
        cost_usd: float | None = None,
        latency_ms: float | None = None,
        trace_id: str | None = None,
        meta: dict[str, Any] | None = None,
    ) -> MessageRecord:
        def write(session: Session) -> MessageRecord:
            m = session.get(ChatMessage, message_id)
            if m is None:
                raise NotFoundError("Message introuvable.")
            m.content = content
            m.status = status
            m.provider = provider
            m.model = model
            m.tokens_in = tokens_in
            m.tokens_out = tokens_out
            m.cost_usd = cost_usd
            m.latency_ms = latency_ms
            m.trace_id = trace_id
            if meta:
                m.meta = {**(m.meta or {}), **meta}
            return MessageRecord.of(m)

        return await self._db.run(write)

    async def summary(self, conversation_id: str) -> tuple[str, int] | None:
        """Le résumé de la conversation et le dernier message qu'il couvre, s'il y en a un."""

        def read(session: Session) -> tuple[str, int] | None:
            c = session.get(Conversation, conversation_id)
            if c is None or not c.summary or c.summary_upto is None:
                return None
            return c.summary, c.summary_upto

        return await self._db.run(read)

    async def set_summary(self, conversation_id: str, summary: str, upto: int) -> None:
        def write(session: Session) -> None:
            c = session.get(Conversation, conversation_id)
            if c is None:
                raise NotFoundError("Conversation introuvable.")
            c.summary = summary
            c.summary_upto = upto

        await self._db.run(write)

    async def attente(self, conversation_id: str) -> tuple[int, str] | None:
        """Le souvenir sur lequel une question est posée, et la réponse qui la contient."""

        def read(session: Session) -> tuple[int, str] | None:
            c = session.get(Conversation, conversation_id)
            if c is None or c.attente_souvenir is None:
                return None
            return c.attente_souvenir, c.attente_question or ""

        return await self._db.run(read)

    async def set_attente(
        self, conversation_id: str, souvenir: int | None, question: str = ""
    ) -> None:
        """`souvenir` None : plus de question en attente."""

        def write(session: Session) -> None:
            c = session.get(Conversation, conversation_id)
            if c is not None:
                c.attente_souvenir = souvenir
                c.attente_question = question if souvenir is not None else None

        await self._db.run(write)

    async def oubli_attendu(self, conversation_id: str) -> bool:
        def read(session: Session) -> bool:
            c = session.get(Conversation, conversation_id)
            return c is not None and c.oubli_attendu

        return await self._db.run(read)

    async def set_oubli_attendu(self, conversation_id: str, attendu: bool) -> None:
        def write(session: Session) -> None:
            c = session.get(Conversation, conversation_id)
            if c is not None:
                c.oubli_attendu = attendu

        await self._db.run(write)

    async def messages(self, conversation_id: str, *, limit: int = 200) -> list[MessageRecord]:
        def read(session: Session) -> list[MessageRecord]:
            rows = session.scalars(
                select(ChatMessage)
                .where(ChatMessage.conversation_id == conversation_id)
                .order_by(ChatMessage.id.desc())
                .limit(limit)
            )
            return [MessageRecord.of(m) for m in reversed(list(rows))]

        return await self._db.run(read)

    async def index_exchange(self, user: MessageRecord, assistant: MessageRecord) -> bool:
        """Vectorise un échange (question + réponse) pour le retrouver plus tard par le sens.
        Faux si le modèle de sens n'est pas prêt."""
        passage = f"{user.content}\n{assistant.content}"[:2000]
        try:
            vector = (await self._embedder.embed([passage], "passage"))[0]
        except Exception:
            log.warning("message_embedding_unavailable")
            return False
        await self.index.upsert(user.id, vector)
        return True

    async def index_missing(self) -> int:
        """Les échanges passés sans vecteur pour ce modèle (le modèle de sens a changé) le
        reçoivent, du plus récent au plus ancien, puis les longues réponses leurs phrases.
        Rend le nombre d'échanges et de réponses indexés ; s'arrête si le modèle n'est pas
        prêt (la suite se fera au prochain démarrage)."""

        def missing(session: Session) -> list[tuple[MessageRecord, MessageRecord]]:
            indexed = select(Embedding.owner_id).where(
                Embedding.owner_type == self.index.owner_type,
                Embedding.model == self.index.model_id,
            )
            asked = session.scalars(
                select(ChatMessage)
                .where(ChatMessage.role == "user", ChatMessage.id.not_in(indexed))
                .order_by(ChatMessage.id.desc())
            ).all()
            pairs = []
            for user in asked:
                reply = session.scalar(
                    select(ChatMessage)
                    .where(
                        ChatMessage.conversation_id == user.conversation_id,
                        ChatMessage.id > user.id,
                        ChatMessage.role == "assistant",
                    )
                    .order_by(ChatMessage.id)
                    .limit(1)
                )
                if reply is not None and reply.status == "ok" and reply.content:
                    pairs.append((MessageRecord.of(user), MessageRecord.of(reply)))
            return pairs

        done = 0
        for user, reply in await self._db.run(missing):
            if not await self.index_exchange(user, reply):
                return done
            done += 1
        return done + await self.phrases.completer()

    async def index_request(self, message: MessageRecord) -> None:
        try:
            vector = (await self._embedder.embed([message.content[:1000]], "query"))[0]
        except Exception:
            log.warning("request_embedding_unavailable")
            return
        await self.requests.upsert(message.id, vector)

    async def similar_requests(
        self, message: MessageRecord, *, since: datetime, k: int = 20
    ) -> list[tuple[MessageRecord, float]]:
        """Tes demandes passées proches de celle-ci (elle-même exclue), les plus proches d'abord."""
        try:
            vector = (await self._embedder.embed([message.content[:1000]], "query"))[0]
        except Exception:
            return []
        hits = dict(await self.requests.search(vector, k + 1))
        hits.pop(message.id, None)
        if not hits:
            return []

        def load(session: Session) -> list[tuple[MessageRecord, float]]:
            rows = session.scalars(
                select(ChatMessage).where(
                    ChatMessage.id.in_(list(hits)),
                    ChatMessage.role == "user",
                    ChatMessage.created_at >= since,
                )
            )
            found = [(MessageRecord.of(r), round(hits[r.id], 4)) for r in rows]
            return sorted(found, key=lambda pair: -pair[1])

        return await self._db.run(load)
