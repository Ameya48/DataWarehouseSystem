"""
models.py - Domain dataclasses for WarehouseX.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from datetime import datetime


# ── Schema / Table ────────────────────────────────────────────────────────────

@dataclass
class ColumnDef:
    """Definition of a single table column."""
    name: str
    data_type: str          # e.g. "string", "int", "float", "datetime"
    nullable: bool = True
    is_partition_key: bool = False


@dataclass
class TableSchema:
    """Full schema for a managed table."""
    table_id: str
    table_name: str
    columns: List[ColumnDef]
    partition_key: str
    replication_factor: int = 2
    owner: str = "system"
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    version: int = 1


@dataclass
class SchemaVersion:
    """Versioned snapshot of a table schema."""
    schema_id: str
    table_id: str
    version: int
    column_definitions: List[Dict]   # serialisable form of ColumnDef list
    effective_timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())


# ── Storage / Partitions ──────────────────────────────────────────────────────

@dataclass
class Partition:
    """A single partition of a table stored across one or more nodes."""
    partition_id: str
    table_id: str
    partition_key_value: str
    storage_nodes: List[str]
    replica_status: str = "healthy"
    last_modified: str = field(default_factory=lambda: datetime.utcnow().isoformat())


# ── ETL ───────────────────────────────────────────────────────────────────────

@dataclass
class ETLJob:
    """Represents a single ETL job execution."""
    job_id: str
    job_name: str
    source: str
    target_table: str
    status: str = "pending"          # pending | running | completed | failed
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    records_extracted: int = 0
    records_loaded: int = 0
    records_rejected: int = 0
    error_message: Optional[str] = None
    checkpoint: Optional[str] = None


@dataclass
class LoadResult:
    """Summary of a loader operation."""
    table: str
    partitions_written: int
    records_loaded: int
    bytes_written: int


# ── Query ─────────────────────────────────────────────────────────────────────

@dataclass
class QueryRecord:
    """Audit record for a single query execution."""
    query_id: str
    user: str
    sql_text: str
    submitted_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    completed_at: Optional[str] = None
    status: str = "pending"          # pending | running | completed | failed
    rows_returned: int = 0
    bytes_scanned: int = 0
    node_id: str = "node-0"


# ── Access Control ────────────────────────────────────────────────────────────

@dataclass
class Role:
    """A named set of permissions."""
    role_id: str
    name: str
    permissions: Dict[str, List[str]]   # resource -> [actions]


@dataclass
class User:
    """A platform user."""
    user_id: str
    username: str
    password_hash: str
    roles: List[str] = field(default_factory=list)
    session_token: Optional[str] = None
    last_active: Optional[str] = None


# ── Backup ────────────────────────────────────────────────────────────────────

@dataclass
class BackupRecord:
    """Metadata about a single backup."""
    backup_id: str
    backup_type: str         # "full" | "incremental"
    timestamp: str
    path: str
    checksum: str
    status: str = "completed"   # completed | failed | verifying


# ── Monitoring ────────────────────────────────────────────────────────────────

@dataclass
class MetricSnapshot:
    """A single metric data point."""
    component: str
    metric_name: str
    value: Any
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())
