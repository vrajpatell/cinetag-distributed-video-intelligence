"""Baseline core tables for fresh PostgreSQL installations.

Older installations created these tables before adopting Alembic.
"""

from alembic import op

revision = "20260501_00_core_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS audit_logs (
            id SERIAL NOT NULL,
            actor VARCHAR(128) NOT NULL,
            action VARCHAR(128) NOT NULL,
            entity_type VARCHAR(64) NOT NULL,
            entity_id INTEGER NOT NULL,
            before_json JSON,
            after_json JSON,
            created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            PRIMARY KEY (id)
        )
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS video_assets (
            id SERIAL NOT NULL,
            title VARCHAR(255),
            original_filename VARCHAR(255) NOT NULL,
            storage_key VARCHAR(512) NOT NULL,
            status VARCHAR(32) NOT NULL,
            summary TEXT,
            duration_seconds FLOAT,
            width INTEGER,
            height INTEGER,
            codec VARCHAR(64),
            bitrate INTEGER,
            frame_rate FLOAT,
            file_size_bytes INTEGER,
            created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            PRIMARY KEY (id),
            UNIQUE (storage_key)
        )
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS embedding_records (
            id SERIAL NOT NULL,
            video_id INTEGER NOT NULL,
            entity_type VARCHAR(64) NOT NULL,
            entity_id INTEGER NOT NULL,
            embedding JSON NOT NULL,
            text TEXT NOT NULL,
            created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(video_id) REFERENCES video_assets (id)
        )
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS frame_samples (
            id SERIAL NOT NULL,
            video_id INTEGER NOT NULL,
            timestamp_seconds FLOAT NOT NULL,
            storage_key VARCHAR(512) NOT NULL,
            description TEXT,
            created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(video_id) REFERENCES video_assets (id)
        )
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS generated_tags (
            id SERIAL NOT NULL,
            video_id INTEGER NOT NULL,
            tag_type VARCHAR(64) NOT NULL,
            tag_value VARCHAR(255) NOT NULL,
            confidence FLOAT,
            source VARCHAR(32) NOT NULL,
            status VARCHAR(32) NOT NULL,
            rationale TEXT,
            created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(video_id) REFERENCES video_assets (id)
        )
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS processing_jobs (
            id SERIAL NOT NULL,
            video_id INTEGER NOT NULL,
            status VARCHAR(32) NOT NULL,
            current_stage VARCHAR(128),
            error_message TEXT,
            retry_count INTEGER NOT NULL,
            started_at TIMESTAMP WITHOUT TIME ZONE,
            completed_at TIMESTAMP WITHOUT TIME ZONE,
            created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(video_id) REFERENCES video_assets (id)
        )
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS scene_segments (
            id SERIAL NOT NULL,
            video_id INTEGER NOT NULL,
            start_time_seconds FLOAT NOT NULL,
            end_time_seconds FLOAT NOT NULL,
            summary TEXT,
            created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(video_id) REFERENCES video_assets (id)
        )
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS transcripts (
            id SERIAL NOT NULL,
            video_id INTEGER NOT NULL,
            text TEXT NOT NULL,
            language VARCHAR(32),
            confidence FLOAT,
            created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            PRIMARY KEY (id),
            UNIQUE (video_id),
            FOREIGN KEY(video_id) REFERENCES video_assets (id)
        )
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS processing_stage_runs (
            id SERIAL NOT NULL,
            job_id INTEGER NOT NULL,
            stage_name VARCHAR(128) NOT NULL,
            status VARCHAR(32) NOT NULL,
            started_at TIMESTAMP WITHOUT TIME ZONE,
            completed_at TIMESTAMP WITHOUT TIME ZONE,
            duration_ms INTEGER,
            error_message TEXT,
            PRIMARY KEY (id),
            FOREIGN KEY(job_id) REFERENCES processing_jobs (id)
        )
    """)


def downgrade() -> None:
    # These tables may predate Alembic and contain user data.
    pass
