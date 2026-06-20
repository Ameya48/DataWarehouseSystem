"""
columnar_store.py
-----------------
Simulated columnar storage layer using pandas + CSV/Parquet.
Each partition is stored as a separate file, with optional
replica copies to simulate distributed replication.
"""

import os
import logging
import shutil
from datetime import datetime
from typing import List, Optional

import pandas as pd

from warehousex.config import STORAGE_PATH, REPLICATION_FACTOR

logger = logging.getLogger("warehousex.storage")


class ColumnarStore:
    """
    Columnar storage backend.
    Uses Parquet (columnar) when pyarrow is available, falls back to
    gzip-compressed CSV otherwise.  Replicas are written to
    replica_<n>/ sub-directories to simulate distributed nodes.
    """

    def __init__(self, storage_path: str = STORAGE_PATH):
        self.storage_path = storage_path
        os.makedirs(storage_path, exist_ok=True)
        self._use_parquet = self._check_parquet()
        logger.info("ColumnarStore ready at %s (parquet=%s)",
                    storage_path, self._use_parquet)

    # ── Internal ──────────────────────────────────────────────────────────────

    @staticmethod
    def _check_parquet() -> bool:
        try:
            import pyarrow  # noqa: F401
            return True
        except ImportError:
            return False

    def _table_dir(self, table_name: str) -> str:
        path = os.path.join(self.storage_path, table_name)
        os.makedirs(path, exist_ok=True)
        return path

    def _partition_filename(self, partition_key: str) -> str:
        safe = str(partition_key).replace("/", "_").replace(" ", "_")
        return f"part_{safe}.parquet" if self._use_parquet else f"part_{safe}.csv.gz"

    def _file_path(self, table_name: str, partition_key: str) -> str:
        return os.path.join(self._table_dir(table_name),
                            self._partition_filename(partition_key))

    # ── Public API ────────────────────────────────────────────────────────────

    def write_partition(
        self,
        table_name: str,
        partition_key: str,
        data: pd.DataFrame,
        replication_factor: int = REPLICATION_FACTOR,
    ) -> int:
        """
        Write a DataFrame as a columnar partition.
        Returns bytes written (primary copy).
        """
        if data.empty:
            logger.warning("Skipping empty partition %s for table %s",
                           partition_key, table_name)
            return 0

        primary_path = self._file_path(table_name, partition_key)
        if self._use_parquet:
            data.to_parquet(primary_path, index=False, compression="snappy")
        else:
            data.to_csv(primary_path, index=False, compression="gzip")

        bytes_written = os.path.getsize(primary_path)

        # Write replicas
        for i in range(1, replication_factor):
            replica_dir = os.path.join(self._table_dir(table_name), f"replica_{i}")
            os.makedirs(replica_dir, exist_ok=True)
            replica_path = os.path.join(replica_dir,
                                        self._partition_filename(partition_key))
            shutil.copy2(primary_path, replica_path)

        logger.debug("Wrote partition '%s' for table '%s' (%d rows, %d bytes)",
                     partition_key, table_name, len(data), bytes_written)
        return bytes_written

    def read_partition(self, table_name: str, partition_key: str) -> Optional[pd.DataFrame]:
        """Load a partition back as a DataFrame."""
        path = self._file_path(table_name, partition_key)
        if not os.path.exists(path):
            logger.warning("Partition '%s' not found for table '%s'",
                           partition_key, table_name)
            return None
        if self._use_parquet:
            return pd.read_parquet(path)
        return pd.read_csv(path, compression="gzip")

    def read_table(self, table_name: str) -> Optional[pd.DataFrame]:
        """Read all partitions of a table and concatenate."""
        partitions = self.list_partitions(table_name)
        if not partitions:
            return None
        frames = []
        for pk in partitions:
            df = self.read_partition(table_name, pk)
            if df is not None:
                frames.append(df)
        return pd.concat(frames, ignore_index=True) if frames else None

    def list_partitions(self, table_name: str) -> List[str]:
        """Return partition keys (derived from filenames) for a table."""
        tdir = os.path.join(self.storage_path, table_name)
        if not os.path.isdir(tdir):
            return []
        keys = []
        ext = ".parquet" if self._use_parquet else ".csv.gz"
        for fname in os.listdir(tdir):
            if fname.startswith("part_") and fname.endswith(ext):
                # strip "part_" prefix and extension
                key = fname[5:-len(ext)]
                keys.append(key)
        return sorted(keys)

    def delete_partition(self, table_name: str, partition_key: str):
        """Remove a partition and all its replicas."""
        path = self._file_path(table_name, partition_key)
        if os.path.exists(path):
            os.remove(path)
        tdir = self._table_dir(table_name)
        for entry in os.listdir(tdir):
            if entry.startswith("replica_"):
                rpath = os.path.join(tdir, entry,
                                     self._partition_filename(partition_key))
                if os.path.exists(rpath):
                    os.remove(rpath)
        logger.info("Deleted partition '%s' from table '%s'.", partition_key, table_name)

    def replicate_partition(self, table_name: str, partition_key: str, target_node: str):
        """Simulate copying a partition to a new storage node."""
        src = self._file_path(table_name, partition_key)
        if not os.path.exists(src):
            logger.error("Source partition not found for replication: %s", src)
            return
        node_dir = os.path.join(self._table_dir(table_name), f"node_{target_node}")
        os.makedirs(node_dir, exist_ok=True)
        dst = os.path.join(node_dir, self._partition_filename(partition_key))
        shutil.copy2(src, dst)
        logger.info("Replicated partition '%s' to node '%s'.", partition_key, target_node)

    def get_storage_stats(self) -> dict:
        """Return storage usage statistics."""
        total_bytes = 0
        table_counts: dict = {}
        partition_counts: dict = {}
        if os.path.isdir(self.storage_path):
            for table_name in os.listdir(self.storage_path):
                tdir = os.path.join(self.storage_path, table_name)
                if not os.path.isdir(tdir):
                    continue
                parts = self.list_partitions(table_name)
                partition_counts[table_name] = len(parts)
                tb = 0
                for fname in os.listdir(tdir):
                    fpath = os.path.join(tdir, fname)
                    if os.path.isfile(fpath):
                        tb += os.path.getsize(fpath)
                table_counts[table_name] = tb
                total_bytes += tb
        return {
            "total_bytes": total_bytes,
            "total_mb": round(total_bytes / (1024 * 1024), 2),
            "bytes_per_table": table_counts,
            "partitions_per_table": partition_counts,
            "total_tables": len(table_counts),
        }

    def apply_compression_stats(self, data: pd.DataFrame) -> dict:
        """
        Estimate compression ratio by comparing raw CSV size vs
        the compressed partition written for a sample.
        """
        import io
        raw_buf = io.StringIO()
        data.to_csv(raw_buf, index=False)
        raw_size = len(raw_buf.getvalue().encode("utf-8"))

        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".csv.gz", delete=False) as tmp:
            tmp_path = tmp.name
        data.to_csv(tmp_path, index=False, compression="gzip")
        compressed_size = os.path.getsize(tmp_path)
        os.remove(tmp_path)

        ratio = round(raw_size / max(compressed_size, 1), 2)
        return {
            "raw_bytes": raw_size,
            "compressed_bytes": compressed_size,
            "compression_ratio": ratio,
        }
