"""Banc d'essai du contexte : quand tu parles à Jarvis, retrouve-t-il le bon échange d'une
ancienne conversation, et le passage utile arrive-t-il jusqu'au modèle ?

    uv run python tools/context_bench.py

Le corpus de l'Historique (history_corpus.py) entre dans une base temporaire par le vrai
chemin (`remplir`, de history_check.py) : chaque échange a son vecteur, chaque longue réponse
ses phrases. Chaque question devient un message dans une nouvelle conversation, avec le vrai
modèle (EmbeddingGemma 2), et le rappel est fait de trois façons, puis passe par ce que fait
le moteur de contexte : 4 échanges au plus, coupés à 600 caractères, gardés au-dessus du
seuil et dans le budget.

- avant : un vecteur par échange, l'échange entier (le rappel d'avant le 14/12/2026, refait
  ici) ;
- phrase seule : les phrases des longues réponses comptent aussi ; un échange trouvé par une
  phrase n'envoie que la demande et cette phrase (refait ici) ;
- livré : le vrai code (`ojarvis.conversations.bibliotheque`), la phrase avec celle d'avant et
  celle d'après.

Mesures, à plusieurs seuils : la bonne conversation est-elle gardée, et en tête ; pour un
détail, le mot témoin arrive-t-il au modèle ; une question sans rapport ramène-t-elle des
souvenirs (parasites) ; combien de caractères partent au modèle.
"""

from __future__ import annotations

import asyncio
import statistics
import tempfile
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from history_check import MODELS, remplir
from history_corpus import QUESTIONS, Question

from ojarvis.context.engine import BUDGETS, RECALL_SHARE, estimate_tokens
from ojarvis.conversations.phrases import phrase
from ojarvis.conversations.store import ConversationStore
from ojarvis.db.engine import Database
from ojarvis.db.migrate import upgrade_to_head
from ojarvis.memory.embeddings import GEMMA_FOLDER, GemmaEmbedder, Vectors

#: Comme le moteur de contexte (`ContextEngine._recall_section`).
K = 4
COUPE = 600
#: 0,71 = l'ancien seuil du moteur (pertinence 0,69 + 0,02) ; 0,74 = celui de l'Historique,
#: que le moteur prend maintenant.
SEUILS = (0.71, 0.72, 0.74, 0.76)
#: Le seuil de chaque façon, pour le détail question par question.
SEUIL = {"avant": 0.71, "phrase seule": 0.74, "livré": 0.74}
#: La part des rappels dans ce qui reste une fois le système et la question comptés.
BUDGET = int(BUDGETS["app"] * 0.85 * RECALL_SHARE)


@dataclass(frozen=True, slots=True)
class Rappel:
    conversation: str
    texte: str
    score: float


@dataclass(frozen=True, slots=True)
class Echange:
    conversation: str
    titre: str
    demande: str
    reponse: str


async def echanges(store: ConversationStore, noms: dict[str, str]) -> dict[int, Echange]:
    """Chaque demande du corpus et la réponse qui la suit, sous l'id de la demande."""
    par_id: dict[int, Echange] = {}
    for conversation_id, nom in noms.items():
        titre = (await store.get(conversation_id)).title
        messages = await store.messages(conversation_id)
        for demande, reponse in pairwise(messages):
            if demande.role == "user" and reponse.role == "assistant":
                par_id[demande.id] = Echange(nom, titre, demande.content, reponse.content)
    return par_id


async def livre(store: ConversationStore, noms: dict[str, str], texte: str) -> list[Rappel]:
    passages = await store.bibliotheque.rappeler(texte, k=K)
    return [
        Rappel(noms[p.conversation_id], f"« {p.titre} » — {p.texte}"[:COUPE], p.score)
        for p in passages
    ]


async def refait(
    store: ConversationStore, par_id: dict[int, Echange], vecteur: Vectors, *, phrases: bool
) -> list[Rappel]:
    """« avant » (sans les phrases) et « phrase seule », refaits pour la comparaison."""
    meilleurs: dict[int, tuple[float, int | None]] = {}
    for demande_id, score in await store.index.search(vecteur, K * 3):
        meilleurs[demande_id] = (score, None)
    for demande_id, numero, score in (
        await store.phrases.chercher(vecteur, K * 3) if phrases else []
    ):
        if score > meilleurs.get(demande_id, (-1.0, None))[0]:
            meilleurs[demande_id] = (score, numero)
    rappels: list[Rappel] = []
    for demande_id, (score, rang) in sorted(meilleurs.items(), key=lambda kv: -kv[1][0])[:K]:
        e = par_id[demande_id]
        extrait = phrase(e.reponse, rang) if rang is not None else None
        contenu = f"Toi : {e.demande}\nJarvis : {f'… {extrait} …' if extrait else e.reponse}"
        rappels.append(Rappel(e.conversation, f"« {e.titre} » — {contenu}"[:COUPE], score))
    return rappels


def garder(rappels: list[Rappel], seuil: float) -> list[Rappel]:
    """Comme le moteur : au-dessus du seuil, les meilleurs d'abord, dans le budget."""
    gardes: list[Rappel] = []
    utilises = 0
    for r in sorted(rappels, key=lambda r: -r.score):
        jetons = estimate_tokens(r.texte)
        if r.score >= seuil and utilises + jetons <= BUDGET:
            gardes.append(r)
            utilises += jetons
    return gardes


def ligne(nom: str, seuil: float, resultats: list[tuple[Question, list[Rappel]]]) -> str:
    avec = [(q, g) for q, g in resultats if q.attendue]
    gardee = sum(q.attendue in {r.conversation for r in g} for q, g in avec)
    tete = sum(bool(g) and g[0].conversation == q.attendue for q, g in avec)
    details = [(q, g) for q, g in avec if q.temoin]
    arrive = sum(
        any(r.conversation == q.attendue and q.temoin in r.texte for r in g)
        for q, g in details
        if q.temoin
    )
    sans = [g for q, g in resultats if q.attendue is None]
    parasites = sum(bool(g) for g in sans)
    intrus = statistics.mean(sum(r.conversation != q.attendue for r in g) for q, g in resultats)
    caracteres = statistics.mean(sum(len(r.texte) for r in g) for _, g in resultats)
    return (
        f"{nom:<12} {seuil:.2f}  {gardee:>2}/{len(avec)}  {tete:>2}/{len(avec)}  "
        f"{arrive:>2}/{len(details)}  {parasites:>2}/{len(sans)}  {intrus:5.2f}  {caracteres:6.0f}"
    )


async def main() -> None:
    lecteur = GemmaEmbedder(MODELS / GEMMA_FOLDER)
    await lecteur.ensure()
    with tempfile.TemporaryDirectory() as dossier:
        chemin = Path(dossier) / "contexte.db"
        upgrade_to_head(chemin)
        store = ConversationStore(Database(chemin), lecteur)
        await store.start()
        noms = await remplir(store)
        par_id = await echanges(store, noms)
        facons: dict[str, list[tuple[Question, list[Rappel]]]] = {f: [] for f in SEUIL}
        for q in QUESTIONS:
            vecteur = (await lecteur.embed([q.texte], "query"))[0]
            avant = await refait(store, par_id, vecteur, phrases=False)
            facons["avant"].append((q, avant))
            seule = await refait(store, par_id, vecteur, phrases=True)
            facons["phrase seule"].append((q, seule))
            facons["livré"].append((q, await livre(store, noms, q.texte)))
    print(f"budget des rappels : {BUDGET} jetons ; {K} échanges au plus, coupés à {COUPE}")
    print("façon        seuil  gardée  en tête  détail  parasites  intrus  caractères")
    for nom, resultats in facons.items():
        for seuil in SEUILS:
            gardes = [(q, garder(r, seuil)) for q, r in resultats]
            print(ligne(nom, seuil, gardes))
    seuils = ", ".join(f"{nom} {seuil:.2f}" for nom, seuil in SEUIL.items())
    print(f"\nle mot témoin arrive-t-il au modèle ? ({seuils})")
    for i, q in enumerate(QUESTIONS):
        if not q.temoin:
            continue
        marques = []
        for nom, resultats in facons.items():
            g = garder(resultats[i][1], SEUIL[nom])
            ok = any(r.conversation == q.attendue and q.temoin in r.texte for r in g)
            marques.append(f"{nom} {'oui' if ok else 'non'}")
        print(f"   {q.attendue:<12} « {q.temoin} » : {', '.join(marques)}")


if __name__ == "__main__":
    asyncio.run(main())
