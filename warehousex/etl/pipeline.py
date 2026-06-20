"""
pipeline.py
-----------
Orchestrates the end-to-end ETL flow: Extract → Transform → Load.
Handles checkpointing, retry with exponential back-off,
and produces a final execution summary report.
"""

import json
import logging
import os
import time
from datetime import datetime
from typing import Any, Dict, Optional

from warehousex.config import CHECKPOINT_DIR, MAX_RETRIES, BACKOFF_BASE
from warehousex.etl.extractor import Extractor
from warehousex.etl.transformer import Transformer
from warehousex.etl.loader import Loader
from warehousex.metadata.metadata_manager import MetadataManager
from warehousex.models import ETLJob

logger = logging.getLogger("warehousex.etl.pipeline")

os.makedirs(CHECKPOINT_DIR, exist_ok=True)


class ETLPipeline:
    """Orchestrates Extract → Transform → Load with retry and checkpointing."""

    def __init__(
        self,
        extractor: Extractor,
        transformer: Transformer,
        loader: Loader,
        metadata: MetadataManager,
    ):
        self.extractor = extractor
        self.transformer = transformer
        self.loader = loader
        self.metadata = metadata

    # ── Core ETL run ──────────────────────────────────────────────────────────

    def run_job(
        self,
        job: ETLJob,
        source_path: str,
        target_table: str,
        partition_col: str,
        transform_config: Optional[Dict] = None,
        watermark_col: Optional[str] = None,
        watermark_val: Optional[Any] = None,
        source_type: str = "csv",
        records: Optional[list] = None,
    ) -> Dict:
        """
        Execute a full ETL job:
        1. Extract from source
        2. Apply transformations
        3. Load to columnar store
        4. Update metadata
        5. Return summary
        """
        job.status = "running"
        job.start_time = datetime.utcnow().isoformat()
        self.metadata.log_etl_job(job)
        t0 = time.time()

        try:
            # ── Extract ───────────────────────────────────────────────────────
            logger.info("[%s] Extracting from '%s'...", job.job_id, source_path)
            if source_type == "csv":
                df, _ = self.extractor.extract_csv(
                    source_path, watermark_col, watermark_val
                )
            elif source_type == "json":
                df, _ = self.extractor.extract_json(source_path)
            elif source_type == "memory" and records is not None:
                df, _ = self.extractor.extract_dataframe(records, source_name=source_path)
            else:
                df, _ = self.extractor.extract_streaming(
                    records or [], topic=source_path
                )
            job.records_extracted = len(df)
            logger.info("[%s] Extracted %d rows.", job.job_id, job.records_extracted)

            # ── Transform ─────────────────────────────────────────────────────
            if transform_config:
                self.transformer.config = transform_config
            self.transformer.rejected_records.clear()
            df = self.transformer.apply_all(df)
            job.records_rejected = len(self.transformer.rejected_records)

            # ── Checkpoint before load ────────────────────────────────────────
            self.checkpoint_job(job)

            # ── Load ──────────────────────────────────────────────────────────
            result = self.loader.full_load(target_table, df, partition_col)
            job.records_loaded = result.records_loaded

            # ── Finalise ──────────────────────────────────────────────────────
            job.status = "completed"
            job.end_time = datetime.utcnow().isoformat()
            self.metadata.update_etl_job(job)

        except Exception as exc:
            job.status = "failed"
            job.end_time = datetime.utcnow().isoformat()
            job.error_message = str(exc)
            self.metadata.update_etl_job(job)
            logger.error("[%s] ETL job failed: %s", job.job_id, exc)
            raise

        elapsed = round(time.time() - t0, 2)
        summary = self.generate_summary(job, elapsed)
        return summary

    # ── Retry wrapper ─────────────────────────────────────────────────────────

    def run_with_retry(self, job: ETLJob, *args,
                       max_retries: int = MAX_RETRIES, **kwargs) -> Dict:
        """Run the job with exponential back-off retries on failure."""
        attempt = 0
        last_exc = None
        while attempt <= max_retries:
            try:
                if attempt > 0:
                    wait = BACKOFF_BASE * (2 ** (attempt - 1))
                    logger.warning("[%s] Retry %d/%d in %ds...",
                                   job.job_id, attempt, max_retries, wait)
                    time.sleep(wait)
                    # Reset job for retry
                    job.status = "pending"
                    job.error_message = None
                return self.run_job(job, *args, **kwargs)
            except Exception as exc:
                last_exc = exc
                attempt += 1

        job.status = "failed"
        job.error_message = f"Exhausted {max_retries} retries. Last error: {last_exc}"
        self.metadata.update_etl_job(job)
        logger.error("[%s] All retries exhausted.", job.job_id)
        return self.generate_summary(job, 0)

    # ── Summary ───────────────────────────────────────────────────────────────

    def generate_summary(self, job: ETLJob, elapsed: float = 0) -> Dict:
        """Build and return a human-readable / machine-readable summary dict."""
        summary = {
            "job_id": job.job_id,
            "job_name": job.job_name,
            "status": job.status,
            "source": job.source,
            "target_table": job.target_table,
            "records_extracted": job.records_extracted,
            "records_loaded": job.records_loaded,
            "records_rejected": job.records_rejected,
            "elapsed_seconds": elapsed,
            "start_time": job.start_time,
            "end_time": job.end_time,
            "error": job.error_message,
        }
        lines = [
            f"\n{'─'*55}",
            f"  ETL Job Summary: {job.job_name}",
            f"{'─'*55}",
            f"  Status            : {job.status.upper()}",
            f"  Source            : {job.source}",
            f"  Target Table      : {job.target_table}",
            f"  Records Extracted : {job.records_extracted}",
            f"  Records Loaded    : {job.records_loaded}",
            f"  Records Rejected  : {job.records_rejected}",
            f"  Elapsed Time      : {elapsed}s",
        ]
        if job.error_message:
            lines.append(f"  Error             : {job.error_message}")
        lines.append(f"{'─'*55}")
        logger.info("\n".join(lines))
        return summary

    # ── Checkpointing ─────────────────────────────────────────────────────────

    def checkpoint_job(self, job: ETLJob):
        """Persist current job state to a checkpoint JSON file."""
        path = os.path.join(CHECKPOINT_DIR, f"{job.job_id}.json")
        state = {
            "job_id": job.job_id,
            "status": job.status,
            "records_extracted": job.records_extracted,
            "records_loaded": job.records_loaded,
            "timestamp": datetime.utcnow().isoformat(),
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(state, fh, indent=2)
        job.checkpoint = path
        logger.debug("Checkpoint saved: %s", path)

    def restore_checkpoint(self, job_id: str) -> Optional[Dict]:
        """Load a checkpoint from disk, or None if it does not exist."""
        path = os.path.join(CHECKPOINT_DIR, f"{job_id}.json")
        if not os.path.exists(path):
            return None
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
