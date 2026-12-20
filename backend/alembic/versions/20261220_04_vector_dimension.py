"""Resize the pgvector embedding column to the configured dimension (384 by default).

Revision 20260509_01 created ``embedding_records.embedding_vector`` as
``vector(1536)``, the size of OpenAI ``text-embedding-3-small``. The default
open-source stack embeds with Ollama ``all-minilm``, which emits 384
dimensions, so database-side vector search could never run there.

This revision resizes the column to ``EMBEDDING_VECTOR_DIMENSION`` (default
384), refills it from the JSON ``embedding`` column for every row of that size,
and rebuilds the HNSW cosine index.

The JSON ``embedding`` column is never modified, so nothing is lost: rows of a
different size keep working through the Python search path. Deployments that
embed with OpenAI should set ``EMBEDDING_VECTOR_DIMENSION=1536`` before
upgrading, in which case this revision changes nothing.

Revision ID: 20261220_04_vector_dimension
Revises: 20261127_03_review_notes
Create Date: 2026-12-20
"""

import sqlalchemy as sa
from alembic import op

from app.core.config import get_settings

revision = "20261220_04_vector_dimension"
down_revision = "20261127_03_review_notes"
branch_labels = None
depends_on = None

INDEX_NAME = "ix_embedding_records_vector_hnsw"
# Size created by revision 20260509_01; restored on downgrade.
PREVIOUS_DIMENSION = 1536


def _vector_column_dimension(bind) -> int | None:
    """Return the declared size of ``embedding_vector``, or None when absent or not a vector."""
    row = bind.execute(
        sa.text(
            """
            SELECT a.atttypmod
            FROM pg_attribute a
            JOIN pg_type t ON t.oid = a.atttypid
            WHERE a.attrelid = to_regclass('embedding_records')
              AND a.attname = 'embedding_vector'
              AND NOT a.attisdropped
              AND t.typname = 'vector'
            """
        )
    ).first()
    if row is None:
        return None
    # pgvector stores the dimension as the type modifier; -1 means unsized.
    return int(row[0]) if row[0] is not None and row[0] > 0 else None


def _resize(dimension: int) -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    current = _vector_column_dimension(bind)
    if current is None or current == dimension:
        return

    op.execute(sa.text(f"DROP INDEX IF EXISTS {INDEX_NAME};"))
    # Vectors of the old size cannot be cast to the new one; the JSON column
    # keeps the source values and refills the matching rows below.
    op.execute(
        sa.text(
            f"""
            ALTER TABLE embedding_records
            ALTER COLUMN embedding_vector TYPE vector({dimension})
            USING NULL;
            """
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE embedding_records
            SET embedding_dimension = json_array_length(embedding::json)
            WHERE embedding_dimension IS NULL
              AND embedding IS NOT NULL
              AND json_typeof(embedding::json) = 'array';
            """
        )
    )
    op.execute(
        sa.text(
            f"""
            UPDATE embedding_records
            SET embedding_vector = CAST(embedding::text AS vector({dimension}))
            WHERE embedding IS NOT NULL
              AND json_typeof(embedding::json) = 'array'
              AND json_array_length(embedding::json) = {dimension};
            """
        )
    )
    # HNSW supports up to 2000 dimensions; skip the index rather than fail.
    op.execute(
        sa.text(
            f"""
            DO $$
            BEGIN
              CREATE INDEX IF NOT EXISTS {INDEX_NAME}
              ON embedding_records
              USING hnsw (embedding_vector vector_cosine_ops);
            EXCEPTION WHEN OTHERS THEN
              RAISE NOTICE 'hnsw index skipped: %', SQLERRM;
            END $$;
            """
        )
    )


def upgrade() -> None:
    _resize(int(get_settings().embedding_vector_dimension))


def downgrade() -> None:
    _resize(PREVIOUS_DIMENSION)
