"""
monitor.py
----------
Metrics collection, threshold alerting, and a console dashboard
for all WarehouseX platform components.
"""

import csv
import logging
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

from warehousex.models import MetricSnapshot
from warehousex.metadata.metadata_manager import MetadataManager

logger = logging.getLogger("warehousex.monitor")

try:
    from colorama import Fore, Style, init as colorama_init
    colorama_init(autoreset=True)
    _HAS_COLOR = True
except ImportError:
    _HAS_COLOR = False


def _c(color_code: str, text: str) -> str:
    """Wrap text in a colorama color if available."""
    if _HAS_COLOR:
        return f"{color_code}{text}{Style.RESET_ALL}"
    return text


class Monitor:
    """Real-time metrics collection and alerting."""

    def __init__(self, metadata: MetadataManager):
        self.metadata = metadata
        self._metrics: List[MetricSnapshot] = []
        self._thresholds: Dict[str, float] = {}

    # ── Record & retrieve ─────────────────────────────────────────────────────

    def record_metric(self, component: str, metric_name: str, value: Any):
        """Store a new metric data point."""
        snap = MetricSnapshot(
            component=component,
            metric_name=metric_name,
            value=value,
        )
        self._metrics.append(snap)

    def get_metrics(self, component: Optional[str] = None) -> List[dict]:
        """Return all metrics, optionally filtered by component."""
        results = self._metrics if component is None else [
            m for m in self._metrics if m.component == component
        ]
        return [
            {"component": m.component, "metric": m.metric_name,
             "value": m.value, "timestamp": m.timestamp}
            for m in results
        ]

    def set_threshold(self, metric_name: str, threshold: float):
        """Set an alerting threshold for a metric."""
        self._thresholds[metric_name] = threshold

    def check_thresholds(self) -> List[dict]:
        """Compare latest metric values against thresholds. Return alerts."""
        alerts = []
        # Build latest value map
        latest: Dict[str, Any] = {}
        for m in self._metrics:
            latest[m.metric_name] = m.value

        for mname, threshold in self._thresholds.items():
            val = latest.get(mname)
            if val is not None:
                try:
                    if float(val) > threshold:
                        alerts.append({
                            "metric": mname,
                            "value": val,
                            "threshold": threshold,
                            "level": "WARNING",
                        })
                except (TypeError, ValueError):
                    pass
        return alerts

    # ── System health ─────────────────────────────────────────────────────────

    def get_system_health(self) -> dict:
        """Aggregate health data from all components."""
        catalog_stats = self.metadata.get_table_stats()
        etl_jobs = self.metadata.get_etl_jobs()
        queries = self.metadata.get_query_history(limit=50)

        # ETL metrics
        completed = sum(1 for j in etl_jobs if j["status"] == "completed")
        failed    = sum(1 for j in etl_jobs if j["status"] == "failed")
        total_etl = len(etl_jobs)

        # Query metrics
        q_completed = sum(1 for q in queries if q["status"] == "completed")
        total_rows  = sum(q.get("rows_returned", 0) for q in queries)

        return {
            "timestamp": datetime.utcnow().isoformat(),
            "catalog": catalog_stats,
            "etl": {
                "total_jobs": total_etl,
                "completed": completed,
                "failed": failed,
                "success_rate": f"{round(completed/max(total_etl,1)*100,1)}%",
            },
            "queries": {
                "total": len(queries),
                "completed": q_completed,
                "total_rows_returned": total_rows,
            },
        }

    # ── Console dashboard ─────────────────────────────────────────────────────

    def print_dashboard(self):
        """Print a coloured ASCII system health dashboard to stdout."""
        health = self.get_system_health()
        alerts = self.check_thresholds()

        print()
        print(_c(Fore.CYAN if _HAS_COLOR else "", "=" * 60))
        print(_c(Fore.CYAN if _HAS_COLOR else "", "   WarehouseX  —  System Health Dashboard"))
        print(_c(Fore.CYAN if _HAS_COLOR else "", "=" * 60))
        print(f"  Timestamp : {health['timestamp']}")
        print()

        # Catalog
        cat = health["catalog"]
        print(_c(Fore.YELLOW if _HAS_COLOR else "", "  [Catalog]"))
        print(f"    Tables            : {cat['tables']}")
        print(f"    Partitions        : {cat['partitions']}")
        print()

        # ETL
        etl = health["etl"]
        status_color = Fore.GREEN if _HAS_COLOR and etl["failed"] == 0 else Fore.RED if _HAS_COLOR else ""
        print(_c(Fore.YELLOW if _HAS_COLOR else "", "  [ETL Pipeline]"))
        print(f"    Total Jobs        : {etl['total_jobs']}")
        print(f"    Completed         : {_c(status_color, str(etl['completed']))}")
        print(f"    Failed            : {_c(Fore.RED if _HAS_COLOR else '', str(etl['failed']))}")
        print(f"    Success Rate      : {etl['success_rate']}")
        print()

        # Queries
        qry = health["queries"]
        print(_c(Fore.YELLOW if _HAS_COLOR else "", "  [Query Engine]"))
        print(f"    Queries Logged    : {qry['total']}")
        print(f"    Completed         : {qry['completed']}")
        print(f"    Total Rows Served : {qry['total_rows_returned']}")
        print()

        # Alerts
        if alerts:
            print(_c(Fore.RED if _HAS_COLOR else "", "  [⚠ ALERTS]"))
            for a in alerts:
                print(f"    {a['metric']}: {a['value']} > threshold {a['threshold']}")
        else:
            print(_c(Fore.GREEN if _HAS_COLOR else "", "  [✓ No threshold alerts]"))

        print(_c(Fore.CYAN if _HAS_COLOR else "", "=" * 60))
        print()

    # ── CSV export ────────────────────────────────────────────────────────────

    def export_metrics_csv(self, path: str):
        """Write all recorded metrics to a CSV file."""
        with open(path, "w", newline="") as fh:
            writer = csv.DictWriter(
                fh, fieldnames=["component", "metric", "value", "timestamp"]
            )
            writer.writeheader()
            writer.writerows(self.get_metrics())
        logger.info("Metrics exported to '%s'.", path)
