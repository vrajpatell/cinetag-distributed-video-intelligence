"""Revision 20261220_04 resizes ``embedding_vector`` against a real pgvector database.

These tests need PostgreSQL with the pgvector extension, so they are skipped
unless ``CINETAG_TEST_POSTGRES_URL`` names an empty database the test may drop
and recreate tables in, for example::

    CINETAG_TEST_POSTGRES_URL=postgresql+psycopg://postgres@localhost:5432/cinetag_mig pytest \
        app/tests/test_embedding_vector_migration.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from app.core.config import get_settings

PG_URL = os.getenv("CINETAG_TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(not PG_URL, reason="CINETAG_TEST_POSTGRES_URL is not set")

BACKEND_ROOT = Path(__file__).resolve().parents[2]
BEFORE = "20261127_03_review_notes"
HEAD = "20261220_04_vector_dimension"


def _alembic(direction: str, target: str) -> None:
    from alembic.config import Config

    from alembic import command

    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    getattr(command, direction)(cfg, target)


@pytest.fixture()
def pg(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", PG_URL)
    get_settings.cache_clear()
    engine = create_engine(PG_URL, future=True)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    try:
        yield engine
    finally:
        engine.dispose()


def _column_dimension(conn) -> int:
    return conn.execute(
        text(
            "SELECT atttypmod FROM pg_attribute "
            "WHERE attrelid = 'embedding_records'::regclass AND attname = 'embedding_vector'"
        )
    ).scalar_one()


def _seed(conn) -> None:
    conn.execute(
        text(
            "INSERT INTO video_assets "
            "(id, original_filename, storage_key, status, created_at, updated_at) "
            "VALUES (1, 'a.mp4', 'originals/a.mp4', 'review_ready', now(), now())"
        )
    )
    rows = {
        "minilm": [0.5] * 383 + [1e-05],
        "openai": [0.25] * 1536,
        "mock": [0.1] * 16,
    }
    for entity_id, (label, values) in enumerate(rows.items(), start=1):
        conn.execute(
            text(
                "INSERT INTO embedding_records "
                "(video_id, entity_type, entity_id, embedding, embedding_vector, text, created_at) "
                "VALUES (1, :label, :entity_id, CAST(:embedding AS json), "
                "CAST(:vector AS vector(1536)), :snippet, now())"
            ),
            {
                "label": label,
                "snippet": label,
                "entity_id": entity_id,
                "embedding": json.dumps(values),
                "vector": json.dumps(values) if len(values) == 1536 else None,
            },
        )


def _vector_sizes(conn) -> dict[str, int | None]:
    rows = conn.execute(
        text("SELECT entity_type, vector_dims(embedding_vector) FROM embedding_records")
    ).all()
    return dict(rows)


def test_upgrade_resizes_to_384_and_downgrade_restores_1536(pg, monkeypatch):
    monkeypatch.setenv("EMBEDDING_VECTOR_DIMENSION", "384")
    get_settings.cache_clear()

    _alembic("upgrade", BEFORE)
    with pg.begin() as conn:
        assert _column_dimension(conn) == 1536
        _seed(conn)

    _alembic("upgrade", HEAD)
    with pg.begin() as conn:
        assert _column_dimension(conn) == 384
        assert _vector_sizes(conn) == {"minilm": 384, "openai": None, "mock": None}
        dims = dict(
            conn.execute(text("SELECT entity_type, embedding_dimension FROM embedding_records")).all()
        )
        assert dims == {"minilm": 384, "openai": 1536, "mock": 16}
        index = conn.execute(
            text("SELECT indexdef FROM pg_indexes WHERE indexname = 'ix_embedding_records_vector_hnsw'")
        ).scalar_one()
        assert "hnsw" in index and "vector_cosine_ops" in index
        # Database-side cosine search now works with a 384-dimension query.
        distance = conn.execute(
            text(
                "SELECT embedding_vector <=> CAST(:q AS vector(384)) FROM embedding_records "
                "WHERE entity_type = 'minilm'"
            ),
            {"q": json.dumps([0.5] * 383 + [1e-05])},
        ).scalar_one()
        assert distance == pytest.approx(0.0, abs=1e-6)

    _alembic("downgrade", BEFORE)
    with pg.begin() as conn:
        assert _column_dimension(conn) == 1536
        assert _vector_sizes(conn) == {"minilm": None, "openai": 1536, "mock": None}


def test_upgrade_is_a_no_op_when_dimension_already_matches(pg, monkeypatch):
    monkeypatch.setenv("EMBEDDING_VECTOR_DIMENSION", "1536")
    get_settings.cache_clear()

    _alembic("upgrade", BEFORE)
    with pg.begin() as conn:
        _seed(conn)
    _alembic("upgrade", HEAD)
    with pg.begin() as conn:
        assert _column_dimension(conn) == 1536
        assert _vector_sizes(conn) == {"minilm": None, "openai": 1536, "mock": None}
