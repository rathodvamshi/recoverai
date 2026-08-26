"""Small additive schema migrator for the zero-dependency SQLite deployment."""
from __future__ import annotations

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

MIGRATION_VERSION = 2


def migrate(engine: Engine) -> None:
    """Apply additive migrations after metadata creation.

    This intentionally supports the project's existing SQLite/Postgres URL
    without introducing an Alembic runtime dependency in Phase 7A.
    """
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE IF NOT EXISTS schema_migrations "
            "(version INTEGER PRIMARY KEY, applied_at DATETIME NOT NULL)"
        ))
        applied = {row[0] for row in connection.execute(text("SELECT version FROM schema_migrations"))}
        if MIGRATION_VERSION in applied:
            return

        def add_columns(table: str, columns: dict[str, str]) -> None:
            existing = {column["name"] for column in inspect(connection).get_columns(table)}
            for name, definition in columns.items():
                if name not in existing:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {definition}"))

        add_columns("payments", {
            "provider": "VARCHAR(32)",
            "provider_payment_id": "VARCHAR(128)",
            "provider_order_id": "VARCHAR(128)",
            "provider_status": "VARCHAR(64)",
            "provider_created_at": "DATETIME",
            "last_provider_event_id": "VARCHAR(128)",
        })
        add_columns("recovery_cases", {
            "provider": "VARCHAR(32)",
            "provider_payment_id": "VARCHAR(128)",
            "provider_order_id": "VARCHAR(128)",
            "provider_case_reference": "VARCHAR(128)",
            "decision": "VARCHAR(32)",
        })
        add_columns("provider_events", {
            "provider_event_id": "VARCHAR(128)",
            "event_type": "VARCHAR(128)",
            "payload_hash": "VARCHAR(64)",
            "normalized_payload": "JSON",
            "signature_verified": "BOOLEAN DEFAULT 0",
            "processing_status": "VARCHAR(32) DEFAULT 'RECEIVED'",
            "processed_at": "DATETIME",
            "error": "TEXT",
        })
        provider_columns = {column["name"] for column in inspect(connection).get_columns("provider_events")}
        if "provider_event_id" in provider_columns and "event_id" in provider_columns:
            connection.execute(text(
                "UPDATE provider_events SET provider_event_id = event_id "
                "WHERE provider_event_id IS NULL"
            ))
        connection.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_provider_events_provider_event_id "
            "ON provider_events(provider, provider_event_id)"
        ))
        connection.execute(text(
            "CREATE TABLE IF NOT EXISTS provider_operations ("
            "operation_id VARCHAR(64) PRIMARY KEY, case_id VARCHAR(64), operation VARCHAR(32), status VARCHAR(32), "
            "provider VARCHAR(32), provider_link_id VARCHAR(128), short_url VARCHAR(256), environment VARCHAR(32), "
            "test_mode BOOLEAN DEFAULT 0, error TEXT, created_at DATETIME, completed_at DATETIME)"
        ))
        connection.execute(text("CREATE INDEX IF NOT EXISTS idx_op_case ON provider_operations(case_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS idx_op_op ON provider_operations(operation)"))
        connection.execute(text(
            "INSERT INTO schema_migrations(version, applied_at) "
            "VALUES (:version, CURRENT_TIMESTAMP)"), {"version": MIGRATION_VERSION})