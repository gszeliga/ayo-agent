"""Turn traces per model call: one entry per call, and the retrieval time.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-03

`calls` holds one content-free entry per model call of the turn, in order: the phase it ran
in, the model and upstream provider, latency, attempts, finish reason, token counts
(prompt, cached, completion, reasoning), cost, the generation id and how many tool calls it
made. Never text, arguments, reasoning or prompts. `embed_ms` and `search_ms` sum the
turn's knowledge searches; null when it did not search. Rows written before this revision
read back with no calls and no times.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        alter table turn_traces
          add column calls jsonb not null default '[]',
          add column embed_ms int,
          add column search_ms int
        """
    )


def downgrade() -> None:
    op.execute(
        """
        alter table turn_traces
          drop column search_ms,
          drop column embed_ms,
          drop column calls
        """
    )
