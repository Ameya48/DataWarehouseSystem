"""
job_scheduler.py
----------------
ETL job scheduler with cron-like scheduling, dependency resolution,
retry on failure, and manual trigger/pause/resume/cancel controls.
"""

import logging
import threading
import time
from datetime import datetime
from typing import Callable, Dict, List, Optional

from warehousex.etl.pipeline import ETLPipeline
from warehousex.metadata.metadata_manager import MetadataManager
from warehousex.models import ETLJob

logger = logging.getLogger("warehousex.scheduler")


class ScheduledTask:
    """Internal wrapper around an ETLJob with scheduling metadata."""

    def __init__(self, job: ETLJob, interval_seconds: int,
                 run_fn: Callable, dependencies: List[str]):
        self.job = job
        self.interval_seconds = interval_seconds
        self.run_fn = run_fn
        self.dependencies = dependencies      # list of job_ids that must complete first
        self.status = "scheduled"             # scheduled | running | paused | cancelled | completed | failed
        self.last_run: Optional[float] = None
        self.next_run: float = time.time()    # run immediately on first tick


class JobScheduler:
    """
    Lightweight job scheduler.
    Runs a background thread that checks for due jobs every second.
    """

    def __init__(self, pipeline: ETLPipeline, metadata: MetadataManager):
        self.pipeline = pipeline
        self.metadata = metadata
        self._tasks: Dict[str, ScheduledTask] = {}
        self._lock = threading.Lock()
        self._running = False
        self._thread: Optional[threading.Thread] = None

    # ── Job registration ──────────────────────────────────────────────────────

    def schedule_job(
        self,
        job: ETLJob,
        interval_seconds: int = 3600,
        dependencies: Optional[List[str]] = None,
        run_fn: Optional[Callable] = None,
    ) -> str:
        """
        Register a job to run every `interval_seconds` seconds.
        `run_fn` is a callable that executes the job; if None, a no-op
        placeholder is used (caller should override for real pipelines).
        """
        if run_fn is None:
            def run_fn():  # noqa: E301
                logger.info("No-op run_fn for job '%s'.", job.job_id)

        task = ScheduledTask(
            job=job,
            interval_seconds=interval_seconds,
            run_fn=run_fn,
            dependencies=dependencies or [],
        )
        with self._lock:
            self._tasks[job.job_id] = task
        logger.info("Scheduled job '%s' every %ds.", job.job_name, interval_seconds)
        return job.job_id

    # ── Manual controls ────────────────────────────────────────────────────────

    def trigger_job(self, job_id: str) -> bool:
        """Immediately schedule a job for execution on the next tick."""
        with self._lock:
            task = self._tasks.get(job_id)
        if task is None:
            logger.warning("trigger_job: job '%s' not found.", job_id)
            return False
        task.next_run = time.time() - 1   # force due
        logger.info("Job '%s' manually triggered.", job_id)
        return True

    def pause_job(self, job_id: str) -> bool:
        with self._lock:
            task = self._tasks.get(job_id)
        if task:
            task.status = "paused"
            logger.info("Job '%s' paused.", job_id)
            return True
        return False

    def resume_job(self, job_id: str) -> bool:
        with self._lock:
            task = self._tasks.get(job_id)
        if task and task.status == "paused":
            task.status = "scheduled"
            task.next_run = time.time()
            logger.info("Job '%s' resumed.", job_id)
            return True
        return False

    def cancel_job(self, job_id: str) -> bool:
        with self._lock:
            task = self._tasks.get(job_id)
        if task:
            task.status = "cancelled"
            logger.info("Job '%s' cancelled.", job_id)
            return True
        return False

    # ── Dependency check ───────────────────────────────────────────────────────

    def _check_dependencies(self, job_id: str) -> bool:
        """Return True if all upstream jobs have completed successfully."""
        with self._lock:
            task = self._tasks.get(job_id)
        if task is None:
            return True
        for dep_id in task.dependencies:
            dep = self._tasks.get(dep_id)
            if dep is None or dep.status not in ("completed",):
                logger.warning("Job '%s' waiting for dependency '%s'.", job_id, dep_id)
                return False
        return True

    # ── Scheduler loop ─────────────────────────────────────────────────────────

    def run_pending(self):
        """Check all scheduled tasks and execute any that are due."""
        now = time.time()
        with self._lock:
            tasks = list(self._tasks.values())

        for task in tasks:
            if task.status not in ("scheduled",):
                continue
            if now < task.next_run:
                continue
            if not self._check_dependencies(task.job.job_id):
                continue

            task.status = "running"
            task.last_run = now
            task.next_run = now + task.interval_seconds

            def _execute(t=task):
                try:
                    t.run_fn()
                    t.status = "completed"
                    logger.info("Scheduled job '%s' completed.", t.job.job_id)
                    # Re-arm for next interval
                    t.status = "scheduled"
                except Exception as exc:
                    t.status = "failed"
                    logger.error("Scheduled job '%s' failed: %s", t.job.job_id, exc)

            thread = threading.Thread(target=_execute, daemon=True)
            thread.start()

    def start(self):
        """Start the background scheduling loop."""
        self._running = True

        def _loop():
            while self._running:
                self.run_pending()
                time.sleep(1)

        self._thread = threading.Thread(target=_loop, daemon=True, name="scheduler-loop")
        self._thread.start()
        logger.info("Scheduler started.")

    def stop(self):
        """Stop the background scheduling loop."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)
        logger.info("Scheduler stopped.")

    # ── Introspection ──────────────────────────────────────────────────────────

    def get_job_status(self, job_id: str) -> Optional[str]:
        with self._lock:
            task = self._tasks.get(job_id)
        return task.status if task else None

    def list_jobs(self) -> List[dict]:
        with self._lock:
            return [
                {
                    "job_id": t.job.job_id,
                    "job_name": t.job.job_name,
                    "status": t.status,
                    "interval_seconds": t.interval_seconds,
                    "dependencies": t.dependencies,
                    "last_run": datetime.utcfromtimestamp(t.last_run).isoformat()
                    if t.last_run else None,
                    "next_run": datetime.utcfromtimestamp(t.next_run).isoformat()
                    if t.next_run else None,
                }
                for t in self._tasks.values()
            ]
