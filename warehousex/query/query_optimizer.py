"""
query_optimizer.py
------------------
Computes column statistics, suggests join order, applies predicate
pushdown hints, and maintains zone maps for partition skipping.
"""

import logging
from typing import Dict, List, Tuple

import pandas as pd

logger = logging.getLogger("warehousex.query.optimizer")


class QueryOptimizer:
    """Statistics-based query optimizer."""

    def compute_table_stats(self, df: pd.DataFrame) -> Dict[str, dict]:
        """
        Compute per-column statistics:
        min, max, distinct_count, null_count, row_count.
        """
        stats: Dict[str, dict] = {}
        for col in df.columns:
            series = df[col]
            col_stats: dict = {
                "null_count": int(series.isna().sum()),
                "distinct_count": int(series.nunique()),
                "row_count": len(series),
            }
            numeric = pd.to_numeric(series, errors="coerce")
            if numeric.notna().any():
                col_stats["min"] = float(numeric.min())
                col_stats["max"] = float(numeric.max())
                col_stats["mean"] = float(numeric.mean())
            else:
                col_stats["min"] = str(series.dropna().min()) if not series.dropna().empty else None
                col_stats["max"] = str(series.dropna().max()) if not series.dropna().empty else None
            stats[col] = col_stats
        return stats

    def get_zone_map(self, df: pd.DataFrame, column: str) -> Tuple[object, object]:
        """Return (min, max) for a column — used for Storage Node skip logic."""
        if column not in df.columns:
            return (None, None)
        series = pd.to_numeric(df[column], errors="coerce")
        if series.notna().any():
            return (float(series.min()), float(series.max()))
        s = df[column].dropna()
        if s.empty:
            return (None, None)
        return (str(s.min()), str(s.max()))

    def suggest_join_order(
        self, tables: List[str], stats: Dict[str, dict]
    ) -> List[str]:
        """
        Return tables sorted by row_count ascending (smallest first).
        Smaller tables are typically better as the build side of a hash join.
        """
        def row_count(t: str) -> int:
            s = stats.get(t, {})
            # stats might be keyed by column; fall back to a direct row_count key
            if "row_count" in s:
                return s["row_count"]
            # Aggregate from column stats
            for col_stat in s.values():
                if isinstance(col_stat, dict) and "row_count" in col_stat:
                    return col_stat["row_count"]
            return 0

        ordered = sorted(tables, key=row_count)
        logger.debug("Join order suggestion: %s", ordered)
        return ordered

    def apply_predicate_pushdown(
        self, sql: str, available_partitions: List[str]
    ) -> List[str]:
        """
        Identify partition key filters in the WHERE clause and return
        only the relevant partition keys.

        This is a simplified heuristic: looks for patterns like
        `partition_col = 'value'` or `partition_col IN ('v1','v2')`.
        """
        import re
        # Match: col = 'value' or col = value
        eq_matches = re.findall(r"(\w+)\s*=\s*'?(\w[\w\-]*)'?", sql, re.IGNORECASE)
        in_matches = re.findall(r"(\w+)\s+IN\s+\(([^)]+)\)", sql, re.IGNORECASE)

        filtered_vals = set()
        for _, val in eq_matches:
            filtered_vals.add(val.lower())
        for _, val_list in in_matches:
            for v in val_list.split(","):
                filtered_vals.add(v.strip().strip("'\"").lower())

        if not filtered_vals:
            return available_partitions

        pruned = [p for p in available_partitions
                  if p.lower() in filtered_vals]
        if pruned:
            logger.info("Partition pruning: %d → %d partitions after pushdown.",
                        len(available_partitions), len(pruned))
            return pruned
        # No match — return all (safe fallback)
        return available_partitions

    def estimate_query_cost(self, sql: str, stats: Dict[str, dict]) -> float:
        """
        Rough cost estimate: proportional to total rows scanned.
        Returns a unitless cost value (higher = more expensive).
        """
        total_rows = 0
        for tbl_stats in stats.values():
            if isinstance(tbl_stats, dict):
                rc = tbl_stats.get("row_count", 0)
                if not rc:
                    # look inside column stats
                    for v in tbl_stats.values():
                        if isinstance(v, dict):
                            rc = max(rc, v.get("row_count", 0))
                total_rows += rc

        # Penalise for missing WHERE clause
        has_where = "where" in sql.lower()
        multiplier = 1.0 if has_where else 1.5
        cost = total_rows * multiplier
        logger.debug("Estimated query cost: %.0f (rows=%d, where=%s)",
                     cost, total_rows, has_where)
        return cost
