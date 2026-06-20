"""
metadata_manager.py
-------------------
SQLite-backed metadata catalog for WarehouseX.
Stores table schemas, partition maps, ETL job logs,
schema versions, and query history.
"""

import sqlite3
import json
import logging
from datetime import datetime
from typing import List, Optional

from warehousex.config import DB_PATH
from warehousex.models import (
    TableSchema, ColumnDef, Partition, ETLJob,
    SchemaVersion, QueryRecord
)

logger = logging.getLogger("warehousex.metadata")


class MetadataManager:
    """Centralised metadata catalog backed by SQLite."""

    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._init_db()
        logger.info("MetadataManager initialised at %s", db_path)

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_db(self):
        """Create all catalog tables if they do not exist."""
        ddl = """
        CREATE TABLE IF NOT EXISTS tables_catalog (
            table_id        TEXT PRIMARY KEY,
            table_name      TEXT UNIQUE NOT NULL,
            schema_id       TEXT,
            owner           TEXT,
            created_at      TEXT,
            schema_version  INTEGER DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS partitions_catalog (
            partition_id        TEXT PRIMARY KEY,
            table_id            TEXT NOT NULL,
            partition_key_value TEXT,
            storage_nodes       TEXT,
            replica_status      TEXT DEFAULT 'healthy',
            last_modified       TEXT,
            FOREIGN KEY (table_id) REFERENCES tables_catalog(table_id)
        );

        CREATE TABLE IF NOT EXISTS etl_jobs (
            job_id              TEXT PRIMARY KEY,
            job_name            TEXT,
            source              TEXT,
            target_table        TEXT,
            start_time          TEXT,
            end_time            TEXT,
            status              TEXT,
            records_extracted   INTEGER DEFAULT 0,
            records_loaded      INTEGER DEFAULT 0,
            records_rejected    INTEGER DEFAULT 0,
            error_message       TEXT,
            checkpoint          TEXT
        );

        CREATE TABLE IF NOT EXISTS schema_versions (
            schema_id           TEXT PRIMARY KEY,
            table_id            TEXT,
            version             INTEGER,
            column_definitions  TEXT,
            effective_timestamp TEXT,
            FOREIGN KEY (table_id) REFERENCES tables_catalog(table_id)
        );

        CREATE TABLE IF NOT EXISTS query_history (
            query_id        TEXT PRIMARY KEY,
            username        TEXT,
            sql_text        TEXT,
            submitted_at    TEXT,
            completed_at    TEXT,
            status          TEXT,
            rows_returned   INTEGER DEFAULT 0,
            bytes_scanned   INTEGER DEFAULT 0,
            node_id         TEXT
        );
        """
        with self._connect() as conn:
            conn.executescript(ddl)
        logger.debug("Database schema initialised.")

    # ── Tables ─────────────────────────────────────────────────────────────────

    def create_table(self, schema: TableSchema) -> bool:
        """Register a new table and its initial schema version."""
        try:
            with self._connect() as conn:
                conn.execute(
                    """INSERT OR IGNORE INTO tables_catalog
                       (table_id, table_name, schema_id, owner, created_at, schema_version)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (schema.table_id, schema.table_name, f"schema-{schema.table_id}",
                     schema.owner, schema.created_at, schema.version)
                )
            # Persist schema version
            col_defs = [
                {"name": c.name, "data_type": c.data_type,
                 "nullable": c.nullable, "is_partition_key": c.is_partition_key}
                for c in schema.columns
            ]
            sv = SchemaVersion(
                schema_id=f"schema-{schema.table_id}",
                table_id=schema.table_id,
                version=schema.version,
                column_definitions=col_defs,
                effective_timestamp=schema.created_at,
            )
            self.save_schema_version(sv)
            logger.info("Table '%s' registered.", schema.table_name)
            return True
        except Exception as exc:
            logger.error("create_table failed: %s", exc)
            return False

    def get_table(self, table_name: str) -> Optional[dict]:
        """Return table catalog row as a dict, or None if not found."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM tables_catalog WHERE table_name = ?", (table_name,)
            ).fetchone()
        return dict(row) if row else None

    def list_tables(self) -> List[dict]:
        """Return all registered tables."""
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM tables_catalog").fetchall()
        return [dict(r) for r in rows]

    # ── Partitions ─────────────────────────────────────────────────────────────

    def register_partition(self, partition: Partition):
        """Insert or replace a partition record."""
        with self._connect() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO partitions_catalog
                   (partition_id, table_id, partition_key_value,
                    storage_nodes, replica_status, last_modified)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (partition.partition_id, partition.table_id,
                 partition.partition_key_value,
                 json.dumps(partition.storage_nodes),
                 partition.replica_status, partition.last_modified)
            )
        logger.debug("Partition %s registered for table %s.",
                     partition.partition_id, partition.table_id)

    def get_partitions(self, table_id: str) -> List[dict]:
        """Return all partition records for a table."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM partitions_catalog WHERE table_id = ?", (table_id,)
            ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["storage_nodes"] = json.loads(d.get("storage_nodes") or "[]")
            result.append(d)
        return result

    # ── ETL Jobs ───────────────────────────────────────────────────────────────

    def log_etl_job(self, job: ETLJob):
        """Insert a new ETL job record."""
        with self._connect() as conn:
            conn.execute(
                """INSERT OR IGNORE INTO etl_jobs
                   (job_id, job_name, source, target_table, start_time,
                    end_time, status, records_extracted, records_loaded,
                    records_rejected, error_message, checkpoint)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (job.job_id, job.job_name, job.source, job.target_table,
                 job.start_time, job.end_time, job.status,
                 job.records_extracted, job.records_loaded,
                 job.records_rejected, job.error_message, job.checkpoint)
            )

    def update_etl_job(self, job: ETLJob):
        """Update an existing ETL job record."""
        with self._connect() as conn:
            conn.execute(
                """UPDATE etl_jobs SET
                   end_time=?, status=?, records_extracted=?,
                   records_loaded=?, records_rejected=?,
                   error_message=?, checkpoint=?
                   WHERE job_id=?""",
                (job.end_time, job.status, job.records_extracted,
                 job.records_loaded, job.records_rejected,
                 job.error_message, job.checkpoint, job.job_id)
            )

    def get_etl_jobs(self, status: Optional[str] = None) -> List[dict]:
        """Return ETL job history, optionally filtered by status."""
        with self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM etl_jobs WHERE status=? ORDER BY start_time DESC", (status,)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM etl_jobs ORDER BY start_time DESC"
                ).fetchall()
        return [dict(r) for r in rows]

    # ── Schema Versions ────────────────────────────────────────────────────────

    def save_schema_version(self, sv: SchemaVersion):
        """Persist a schema version snapshot."""
        with self._connect() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO schema_versions
                   (schema_id, table_id, version, column_definitions, effective_timestamp)
                   VALUES (?, ?, ?, ?, ?)""",
                (sv.schema_id, sv.table_id, sv.version,
                 json.dumps(sv.column_definitions), sv.effective_timestamp)
            )

    def get_schema_versions(self, table_id: str) -> List[dict]:
        """Return all schema versions for a table, newest first."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM schema_versions WHERE table_id=? ORDER BY version DESC",
                (table_id,)
            ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["column_definitions"] = json.loads(d.get("column_definitions") or "[]")
            result.append(d)
        return result

    # ── Query History ──────────────────────────────────────────────────────────

    def log_query(self, qr: QueryRecord):
        """Insert a query execution record."""
        with self._connect() as conn:
            conn.execute(
                """INSERT OR IGNORE INTO query_history
                   (query_id, username, sql_text, submitted_at, completed_at,
                    status, rows_returned, bytes_scanned, node_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (qr.query_id, qr.user, qr.sql_text, qr.submitted_at,
                 qr.completed_at, qr.status,
                 qr.rows_returned, qr.bytes_scanned, qr.node_id)
            )

    def update_query(self, qr: QueryRecord):
        """Update query record after execution completes."""
        with self._connect() as conn:
            conn.execute(
                """UPDATE query_history SET
                   completed_at=?, status=?, rows_returned=?, bytes_scanned=?
                   WHERE query_id=?""",
                (qr.completed_at, qr.status,
                 qr.rows_returned, qr.bytes_scanned, qr.query_id)
            )

    def get_query_history(self, user: Optional[str] = None, limit: int = 100) -> List[dict]:
        """Return recent query history."""
        with self._connect() as conn:
            if user:
                rows = conn.execute(
                    "SELECT * FROM query_history WHERE username=? ORDER BY submitted_at DESC LIMIT ?",
                    (user, limit)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM query_history ORDER BY submitted_at DESC LIMIT ?", (limit,)
                ).fetchall()
        return [dict(r) for r in rows]

    # ── Search & Stats ─────────────────────────────────────────────────────────

    def search(self, keyword: str) -> dict:
        """Keyword search across table names and schema columns."""
        keyword_like = f"%{keyword}%"
        with self._connect() as conn:
            tables = conn.execute(
                "SELECT * FROM tables_catalog WHERE table_name LIKE ?",
                (keyword_like,)
            ).fetchall()
            schemas = conn.execute(
                "SELECT * FROM schema_versions WHERE column_definitions LIKE ?",
                (keyword_like,)
            ).fetchall()
        return {
            "tables": [dict(r) for r in tables],
            "schemas": [dict(r) for r in schemas],
        }

    def get_table_stats(self) -> dict:
        """Return aggregate platform stats for monitoring."""
        with self._connect() as conn:
            table_count   = conn.execute("SELECT COUNT(*) FROM tables_catalog").fetchone()[0]
            partition_count = conn.execute("SELECT COUNT(*) FROM partitions_catalog").fetchone()[0]
            etl_completed = conn.execute(
                "SELECT COUNT(*) FROM etl_jobs WHERE status='completed'"
            ).fetchone()[0]
            etl_failed    = conn.execute(
                "SELECT COUNT(*) FROM etl_jobs WHERE status='failed'"
            ).fetchone()[0]
            query_count   = conn.execute("SELECT COUNT(*) FROM query_history").fetchone()[0]
        return {
            "tables": table_count,
            "partitions": partition_count,
            "etl_completed": etl_completed,
            "etl_failed": etl_failed,
            "queries_executed": query_count,
        }
