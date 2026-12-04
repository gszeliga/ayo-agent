"""Document cards: a ficha read into fields, one per document.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-04

A table of its own, not columns on `documents`: the card is written and replaced apart
from the document (most documents have none), and keeping `documents` as it is leaves the
list, search and ingestion queries alone. Linked by foreign key and deleted with its
document; replacing or reprocessing a document keeps the row, so the card stays.

`markdown` is the ficha as uploaded (normalized), so a later parser can read it again;
`fields` is what `parser_version` read from it. Both are AYO's content: never logged.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        create table document_cards (
          document_id uuid primary key references documents(id) on delete cascade,
          source_key text not null,
          markdown text not null,
          fields jsonb not null,
          parser_version text not null,
          content_sha256 text not null,
          created_at timestamptz not null default now(),
          updated_at timestamptz not null default now(),
          constraint document_cards_fields_object_check check (jsonb_typeof(fields) = 'object')
        )
        """
    )


def downgrade() -> None:
    op.execute("drop table document_cards")
