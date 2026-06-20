"""
config.py - System-wide configuration constants for WarehouseX.
"""

import os

# ── Paths ─────────────────────────────────────────────────────────────────────
BASE_DIR     = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH      = os.path.join(BASE_DIR, "warehousex.db")
STORAGE_PATH = os.path.join(BASE_DIR, "data", "storage")
BACKUP_PATH  = os.path.join(BASE_DIR, "data", "backups")
LOG_PATH     = os.path.join(BASE_DIR, "logs", "warehousex.log")
USERS_FILE   = os.path.join(BASE_DIR, "data", "users.json")
AUDIT_LOG    = os.path.join(BASE_DIR, "logs", "audit.log")
CHECKPOINT_DIR = os.path.join(BASE_DIR, "data", "checkpoints")

# ── ETL settings ──────────────────────────────────────────────────────────────
MAX_RETRIES         = 3
BACKOFF_BASE        = 5          # seconds (demo; production would be minutes)
MAX_WORKER_NODES    = 32
CHECKPOINT_INTERVAL = 300        # seconds

# ── Storage settings ──────────────────────────────────────────────────────────
REPLICATION_FACTOR  = 2
COMPRESSION_ENABLED = True
NUM_STORAGE_NODES   = 4

# ── Query settings ────────────────────────────────────────────────────────────
CACHE_TTL              = 300     # seconds
MAX_CONCURRENT_QUERIES = 500
QUERY_MEMORY_QUOTA_MB  = 2048

# ── Security settings ─────────────────────────────────────────────────────────
SESSION_TIMEOUT_MINUTES = 30

# ── Monitoring thresholds ─────────────────────────────────────────────────────
CPU_ALERT_THRESHOLD     = 80.0   # percent
STORAGE_ALERT_THRESHOLD = 85.0   # percent

# ── Backup settings ───────────────────────────────────────────────────────────
FULL_BACKUP_RETENTION_DAYS        = 30
INCREMENTAL_BACKUP_RETENTION_DAYS = 7
