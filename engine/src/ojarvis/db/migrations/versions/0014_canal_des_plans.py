"""canal des plans

Le canal où un plan a été proposé (app, telegram…). Ses niveaux et ses descriptions en
dépendent : montrer l'écran sur Telegram est un envoi. L'exécution reprend ce canal, et non
celui où la conversation est née (une conversation de l'app peut reprendre sur Telegram).

Révision : 0014
Précédente : 0013
Créée le : 2026-12-14 15:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | Sequence[str] | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "plans",
        sa.Column("channel", sa.String(length=16), nullable=False, server_default="app"),
    )


def downgrade() -> None:
    # SQLite sait retirer une colonne sans recréer la table.
    op.execute("ALTER TABLE plans DROP COLUMN channel")
