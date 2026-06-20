"""
query_engine.py
---------------
SQL query engine built on SQLite + pandas.
Loads partitions from columnar store into an in-memory SQLite database,
executes ANSI SQL, caches results with TTL, and records query history.
"""

import logging
import sqlite3
import time
import uuid
from datetime import datetime
from typing import Dict, Optional, Tuple

import pandas as pd

from warehousex.config import CACHE_TTL
from warehousex.metadata.metadata_manager import MetadataManager
from warehousex.models import QueryRecord
from warehousex.storage.columnar_store import ColumnarStore

logger = logging.getLogger("warehousex.query")


class QueryEngine:
    """
    Executes SQL against WarehouseX tables.

    Workflow per query:
      1. Check result cache
      2. Load required table partitions into in-memory SQLite
      3. Execute SQL
      4. Cache results
      5. Log query record to metadata
    """

    def __init__(self, store: ColumnarStore, metadata: MetadataManager):
        self.store = store
        self.metadata = metadata
        # cache: sql_text -> (timestamp, DataFrame)
        self._cache: Dict[str, Tuple[float, pd.DataFrame]] = {}
        self._query_count = 0
        self._cache_hits = 0

    # ── Public execute ────────────────────────────────────────────────────────

    def execute(
        self, sql: str, user: str = "anonymous"
    ) -> Tuple[Optional[pd.DataFrame], QueryRecord]:
        """
        Execute a SQL query and return (result_df, QueryRecord).
        Returns (None, record) on error.
        """
        qid = str(uuid.uuid4())[:8]
        qr = QueryRecord(
            query_id=qid,
            user=user,
            sql_text=sql,
            submitted_at=datetime.utcnow().isoformat(),
            status="running",
        )
        self.metadata.log_query(qr)
        self._query_count += 1
        t0 = time.time()

        # Check cache
        cached = self._check_cache(sql)
        if cached is not None:
            self._cache_hits += 1
            qr.status = "completed"
            qr.completed_at = datetime.utcnow().isoformat()
            qr.rows_returned = len(cached)
            qr.bytes_scanned = 0
            self.metadata.update_query(qr)
            logger.info("[Query %s] Cache hit — %d rows.", qid, len(cached))
            return cached, qr

        try:
            # Detect tables referenced in SQL and load them
            tables = self._detect_tables(sql)
            conn = sqlite3.connect(":memory:")
            bytes_scanned = 0
            for tbl in tables:
                df = self.store.read_table(tbl)
                if df is not None:
                    bytes_scanned += df.memory_usage(deep=True).sum()
                    df.to_sql(tbl, conn, if_exists="replace", index=False)
                    logger.debug("[Query %s] Loaded table '%s' (%d rows).", qid, tbl, len(df))

            result = pd.read_sql_query(sql, conn)
            conn.close()

            elapsed = round(time.time() - t0, 3)
            qr.status = "completed"
            qr.completed_at = datetime.utcnow().isoformat()
            qr.rows_returned = len(result)
            qr.bytes_scanned = int(bytes_scanned)
            self.metadata.update_query(qr)

            # Cache result
            self._cache_result(sql, result)

            logger.info("[Query %s] Completed in %.3fs — %d rows returned.",
                        qid, elapsed, len(result))
            return result, qr

        except Exception as exc:
            qr.status = "failed"
            qr.completed_at = datetime.utcnow().isoformat()
            self.metadata.update_query(qr)
            logger.error("[Query %s] Failed: %s", qid, exc)
            return None, qr

    # ── Table detection ───────────────────────────────────────────────────────

    @staticmethod
    def _detect_tables(sql: str):
        """
        Naive SQL parser: find table names after FROM and JOIN keywords.
        Sufficient for the demo workload; replace with a proper parser
        for production use.
        """
        import re
        tokens = re.findall(r'\b(?:FROM|JOIN)\s+(\w+)', sql, re.IGNORECASE)
        return list(dict.fromkeys(tokens))  # deduplicate, preserve order

    # ── Cache ─────────────────────────────────────────────────────────────────

    def _check_cache(self, sql: str) -> Optional[pd.DataFrame]:
        entry = self._cache.get(sql)
        if entry is None:
            return None
        ts, df = entry
        if time.time() - ts > CACHE_TTL:
            del self._cache[sql]
            return None
        return df

    def _cache_result(self, sql: str, result: pd.DataFrame):
        self._cache[sql] = (time.time(), result)

    def invalidate_cache(self, table_name: str):
        """Invalidate all cached queries that reference a given table."""
        to_delete = [
            k for k in self._cache
            if table_name.lower() in k.lower()
        ]
        for k in to_delete:
            del self._cache[k]
        if to_delete:
            logger.info("Invalidated %d cache entries for table '%s'.",
                        len(to_delete), table_name)

    # ── Stats ─────────────────────────────────────────────────────────────────

    def get_engine_stats(self) -> dict:
        return {
            "queries_executed": self._query_count,
            "cache_hits": self._cache_hits,
            "cache_entries": len(self._cache),
            "cache_hit_rate": round(
                self._cache_hits / max(self._query_count, 1) * 100, 1
            ),
        }

    def get_query_history(self, user: Optional[str] = None):
        return self.metadata.get_query_history(user=user)
