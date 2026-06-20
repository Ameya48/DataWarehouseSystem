"""
loader.py
---------
Loads transformed DataFrames into the columnar storage layer,
registers partitions in the metadata catalog, and supports
both full and incremental load modes.
"""

import logging
from datetime import datetime
from typing import Optional
import uuid

import pandas as pd

from warehousex.models import LoadResult, Partition
from warehousex.storage.columnar_store import ColumnarStore
from warehousex.metadata.metadata_manager import MetadataManager

logger = logging.getLogger("warehousex.etl.loader")


class Loader:
    """Writes DataFrames to the columnar store and updates metadata."""

    def __init__(self, store: ColumnarStore, metadata: MetadataManager):
        self.store = store
        self.metadata = metadata

    # ── Single partition load ──────────────────────────────────────────────────

    def load(
        self,
        table_name: str,
        partition_key: str,
        data: pd.DataFrame,
    ) -> LoadResult:
        """Write a single partition to columnar store and register it."""
        bytes_written = self.store.write_partition(table_name, partition_key, data)

        # Resolve table_id from catalog
        tbl = self.metadata.get_table(table_name)
        table_id = tbl["table_id"] if tbl else table_name

        partition = Partition(
            partition_id=str(uuid.uuid4()),
            table_id=table_id,
            partition_key_value=partition_key,
            storage_nodes=["node-0", "node-1"],   # simplified node assignment
            last_modified=datetime.utcnow().isoformat(),
        )
        self.metadata.register_partition(partition)

        logger.info("Loaded %d rows into %s[%s] (%d bytes).",
                    len(data), table_name, partition_key, bytes_written)
        return LoadResult(
            table=table_name,
            partitions_written=1,
            records_loaded=len(data),
            bytes_written=bytes_written,
        )

    # ── Full load ─────────────────────────────────────────────────────────────

    def full_load(
        self,
        table_name: str,
        data: pd.DataFrame,
        partition_col: str,
    ) -> LoadResult:
        """
        Partition `data` by `partition_col` and load each partition.
        Overwrites any existing data for the affected partitions.
        """
        if partition_col not in data.columns:
            logger.warning(
                "Partition column '%s' not found; loading as single partition.",
                partition_col,
            )
            return self.load(table_name, "default", data)

        total_records = 0
        total_bytes = 0
        partitions_written = 0

        for pval, group in data.groupby(partition_col):
            result = self.load(table_name, str(pval), group.reset_index(drop=True))
            total_records += result.records_loaded
            total_bytes += result.bytes_written
            partitions_written += 1

        logger.info("Full load complete: %s — %d partitions, %d rows, %d bytes.",
                    table_name, partitions_written, total_records, total_bytes)
        return LoadResult(
            table=table_name,
            partitions_written=partitions_written,
            records_loaded=total_records,
            bytes_written=total_bytes,
        )

    # ── Incremental load ──────────────────────────────────────────────────────

    def incremental_load(
        self,
        table_name: str,
        data: pd.DataFrame,
        partition_col: str,
        watermark_col: Optional[str] = None,
        watermark_val: Optional[object] = None,
    ) -> LoadResult:
        """
        Load only records newer than `watermark_val` on `watermark_col`.
        Partitions are appended (existing partition files are NOT overwritten).
        """
        if watermark_col and watermark_val is not None and watermark_col in data.columns:
            try:
                filtered = data[
                    pd.to_numeric(data[watermark_col], errors="coerce")
                    > float(watermark_val)
                ]
            except (TypeError, ValueError):
                filtered = data[data[watermark_col].astype(str) > str(watermark_val)]
        else:
            filtered = data

        logger.info("Incremental load for '%s': %d new records after filtering.",
                    table_name, len(filtered))
        return self.full_load(table_name, filtered, partition_col)

    # ── Verification ──────────────────────────────────────────────────────────

    def verify_load(
        self,
        table_name: str,
        partition_key: str,
        expected_count: int,
    ) -> bool:
        """Read back a partition and confirm the row count matches."""
        df = self.store.read_partition(table_name, partition_key)
        if df is None:
            logger.error("verify_load: partition '%s' not found.", partition_key)
            return False
        actual = len(df)
        ok = (actual == expected_count)
        if ok:
            logger.info("verify_load OK: %s[%s] = %d rows.", table_name, partition_key, actual)
        else:
            logger.warning("verify_load MISMATCH: expected %d, got %d for %s[%s].",
                           expected_count, actual, table_name, partition_key)
        return ok
