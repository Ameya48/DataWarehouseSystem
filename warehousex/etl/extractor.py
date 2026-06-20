"""
extractor.py
------------
Extracts data from CSV files, JSON files, in-memory dict lists,
and simulated streaming sources.  Supports watermark-based
incremental extraction.
"""

import json
import logging
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

logger = logging.getLogger("warehousex.etl.extractor")


class Extractor:
    """Unified data extractor supporting multiple source types."""

    # ── CSV ───────────────────────────────────────────────────────────────────

    def extract_csv(
        self,
        filepath: str,
        watermark_col: Optional[str] = None,
        watermark_val: Optional[Any] = None,
    ) -> Tuple[pd.DataFrame, dict]:
        """
        Read a CSV file into a DataFrame.
        If watermark_col and watermark_val are provided, return only rows
        where watermark_col > watermark_val (incremental extraction).
        """
        try:
            df = pd.read_csv(filepath)
            meta = {"source": filepath, "source_type": "csv", "raw_rows": len(df)}
            if watermark_col and watermark_val is not None:
                df = self._apply_watermark(df, watermark_col, watermark_val)
            meta["extracted_rows"] = len(df)
            logger.info("CSV extract: %s → %d rows", filepath, len(df))
            return df, meta
        except Exception as exc:
            logger.error("CSV extract failed for %s: %s", filepath, exc)
            return pd.DataFrame(), {"source": filepath, "error": str(exc)}

    # ── JSON ──────────────────────────────────────────────────────────────────

    def extract_json(self, filepath: str) -> Tuple[pd.DataFrame, dict]:
        """Read a JSON file (array of objects) into a DataFrame."""
        try:
            with open(filepath, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                data = [data]
            df = pd.DataFrame(data)
            meta = {"source": filepath, "source_type": "json", "extracted_rows": len(df)}
            logger.info("JSON extract: %s → %d rows", filepath, len(df))
            return df, meta
        except Exception as exc:
            logger.error("JSON extract failed for %s: %s", filepath, exc)
            return pd.DataFrame(), {"source": filepath, "error": str(exc)}

    # ── In-memory / simulated DB ───────────────────────────────────────────────

    def extract_dataframe(
        self,
        records: List[Dict],
        source_name: str = "in-memory",
    ) -> Tuple[pd.DataFrame, dict]:
        """Convert a list of dicts (e.g. query result) into a DataFrame."""
        df = pd.DataFrame(records)
        meta = {"source": source_name, "source_type": "dataframe",
                "extracted_rows": len(df)}
        logger.info("Dataframe extract: %s → %d rows", source_name, len(df))
        return df, meta

    # ── Streaming (simulated Kafka) ────────────────────────────────────────────

    def extract_streaming(
        self,
        records: List[Dict],
        topic: str = "default-topic",
    ) -> Tuple[pd.DataFrame, dict]:
        """
        Simulate consuming a batch of records from a Kafka-like stream.
        In production this would be replaced by a real Kafka consumer.
        """
        df = pd.DataFrame(records)
        meta = {
            "source": topic,
            "source_type": "streaming",
            "extracted_rows": len(df),
            "offsets": f"0-{len(records)}",
        }
        logger.info("Streaming extract: topic='%s' → %d records", topic, len(df))
        return df, meta

    # ── Watermark helper ──────────────────────────────────────────────────────

    @staticmethod
    def _apply_watermark(
        df: pd.DataFrame,
        col: str,
        val: Any,
    ) -> pd.DataFrame:
        """Filter rows where col > val for incremental loads."""
        if col not in df.columns:
            logger.warning("Watermark column '%s' not found — returning full dataset.", col)
            return df
        try:
            # Try numeric comparison first, fall back to string
            return df[pd.to_numeric(df[col], errors="coerce") > float(val)]
        except (TypeError, ValueError):
            return df[df[col].astype(str) > str(val)]
