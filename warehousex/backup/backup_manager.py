"""
backup_manager.py
-----------------
Handles full and incremental backups, checksum verification,
retention cleanup, and point-in-time restore.
"""

import hashlib
import logging
import os
import shutil
import uuid
from datetime import datetime, timedelta
from typing import List, Optional

from warehousex.config import BACKUP_PATH, STORAGE_PATH, DB_PATH
from warehousex.models import BackupRecord
from warehousex.storage.columnar_store import ColumnarStore
from warehousex.metadata.metadata_manager import MetadataManager

logger = logging.getLogger("warehousex.backup")


class BackupManager:
    """Orchestrates backup and recovery of WarehouseX data."""

    def __init__(
        self,
        store: ColumnarStore,
        metadata: MetadataManager,
        backup_path: str = BACKUP_PATH,
    ):
        self.store = store
        self.metadata = metadata
        self.backup_path = backup_path
        os.makedirs(backup_path, exist_ok=True)
        self._records: List[BackupRecord] = []
        logger.info("BackupManager ready at '%s'.", backup_path)

    # ── Checksum ──────────────────────────────────────────────────────────────

    @staticmethod
    def _compute_checksum(filepath: str) -> str:
        """Compute SHA-256 checksum of a file."""
        sha = hashlib.sha256()
        try:
            with open(filepath, "rb") as fh:
                for chunk in iter(lambda: fh.read(65536), b""):
                    sha.update(chunk)
        except FileNotFoundError:
            return ""
        return sha.hexdigest()

    # ── Full backup ───────────────────────────────────────────────────────────

    def full_backup(self) -> BackupRecord:
        """
        Copy all storage files and the SQLite metadata DB to
        backup_path/full/<timestamp>/.
        """
        ts = datetime.utcnow().strftime("%Y%m%dT%H%M%S")
        dest = os.path.join(self.backup_path, "full", ts)
        os.makedirs(dest, exist_ok=True)

        checksums = {}

        # Copy storage directory
        storage_dest = os.path.join(dest, "storage")
        if os.path.isdir(STORAGE_PATH):
            shutil.copytree(STORAGE_PATH, storage_dest)
            for root, _, files in os.walk(storage_dest):
                for fname in files:
                    fpath = os.path.join(root, fname)
                    checksums[os.path.relpath(fpath, dest)] = self._compute_checksum(fpath)

        # Copy metadata DB
        if os.path.exists(DB_PATH):
            db_dest = os.path.join(dest, "metadata.db")
            shutil.copy2(DB_PATH, db_dest)
            checksums["metadata.db"] = self._compute_checksum(db_dest)

        # Write checksum manifest
        manifest_path = os.path.join(dest, "checksums.txt")
        with open(manifest_path, "w") as fh:
            for path, cksum in checksums.items():
                fh.write(f"{cksum}  {path}\n")

        record = BackupRecord(
            backup_id=str(uuid.uuid4())[:8],
            backup_type="full",
            timestamp=ts,
            path=dest,
            checksum=self._compute_checksum(manifest_path),
            status="completed",
        )
        self._records.append(record)
        logger.info("Full backup completed: %s (%d files).", dest, len(checksums))
        return record

    # ── Incremental backup ────────────────────────────────────────────────────

    def incremental_backup(self, since_timestamp: Optional[str] = None) -> BackupRecord:
        """
        Copy storage files modified after `since_timestamp` (ISO format).
        Falls back to all files if no timestamp provided.
        """
        ts_now = datetime.utcnow().strftime("%Y%m%dT%H%M%S")
        dest = os.path.join(self.backup_path, "incremental", ts_now)
        os.makedirs(dest, exist_ok=True)

        cutoff: Optional[float] = None
        if since_timestamp:
            try:
                cutoff = datetime.fromisoformat(since_timestamp).timestamp()
            except ValueError:
                pass

        copied = 0
        if os.path.isdir(STORAGE_PATH):
            for root, _, files in os.walk(STORAGE_PATH):
                for fname in files:
                    src = os.path.join(root, fname)
                    if cutoff and os.path.getmtime(src) <= cutoff:
                        continue
                    rel = os.path.relpath(src, STORAGE_PATH)
                    dst = os.path.join(dest, "storage", rel)
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    shutil.copy2(src, dst)
                    copied += 1

        record = BackupRecord(
            backup_id=str(uuid.uuid4())[:8],
            backup_type="incremental",
            timestamp=ts_now,
            path=dest,
            checksum="",
            status="completed",
        )
        self._records.append(record)
        logger.info("Incremental backup completed: %d files copied to %s.", copied, dest)
        return record

    # ── Verification ──────────────────────────────────────────────────────────

    def verify_backup(self, backup_id: str) -> bool:
        """Re-compute checksums and compare to the stored manifest."""
        record = next((r for r in self._records if r.backup_id == backup_id), None)
        if record is None:
            logger.error("verify_backup: backup '%s' not found.", backup_id)
            return False

        manifest = os.path.join(record.path, "checksums.txt")
        if not os.path.exists(manifest):
            logger.warning("No checksum manifest found for backup '%s'.", backup_id)
            return False

        ok = True
        with open(manifest) as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                expected_cksum, rel_path = line.split("  ", 1)
                fpath = os.path.join(record.path, rel_path)
                actual = self._compute_checksum(fpath)
                if actual != expected_cksum:
                    logger.error("Checksum mismatch: %s", rel_path)
                    ok = False

        record.status = "verified" if ok else "corrupt"
        logger.info("Backup '%s' verification: %s.", backup_id, "PASSED" if ok else "FAILED")
        return ok

    # ── Restore ───────────────────────────────────────────────────────────────

    def restore(self, backup_id: str, target_path: Optional[str] = None) -> bool:
        """
        Restore backup files.
        If `target_path` is None, restores to the production storage path.
        If provided, restores to an isolated directory (test mode).
        """
        record = next((r for r in self._records if r.backup_id == backup_id), None)
        if record is None:
            logger.error("restore: backup '%s' not found.", backup_id)
            return False

        dest = target_path or STORAGE_PATH
        src_storage = os.path.join(record.path, "storage")
        if os.path.isdir(src_storage):
            if os.path.isdir(dest) and target_path is None:
                shutil.rmtree(dest)
            shutil.copytree(src_storage, dest)

        logger.info("Backup '%s' restored to '%s'.", backup_id, dest)
        return True

    # ── Retention ─────────────────────────────────────────────────────────────

    def cleanup_old_backups(
        self,
        full_retention_days: int = 30,
        incremental_retention_days: int = 7,
    ) -> int:
        """Delete backups older than the retention window. Returns count deleted."""
        cutoff_full = datetime.utcnow() - timedelta(days=full_retention_days)
        cutoff_inc  = datetime.utcnow() - timedelta(days=incremental_retention_days)
        deleted = 0
        for record in list(self._records):
            try:
                ts = datetime.strptime(record.timestamp, "%Y%m%dT%H%M%S")
            except ValueError:
                continue
            cutoff = cutoff_full if record.backup_type == "full" else cutoff_inc
            if ts < cutoff:
                if os.path.isdir(record.path):
                    shutil.rmtree(record.path)
                self._records.remove(record)
                deleted += 1
        logger.info("Cleanup: %d old backups deleted.", deleted)
        return deleted

    # ── Listing ───────────────────────────────────────────────────────────────

    def list_backups(self) -> List[dict]:
        return [
            {
                "backup_id": r.backup_id,
                "type": r.backup_type,
                "timestamp": r.timestamp,
                "path": r.path,
                "status": r.status,
            }
            for r in self._records
        ]
