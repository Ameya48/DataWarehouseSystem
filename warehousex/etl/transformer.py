"""
transformer.py
--------------
Applies configurable transformation rules to a DataFrame:
column renaming, type casting, null imputation, deduplication,
derived columns, and aggregation.  Per-record errors are caught
and rejected records are logged rather than halting the pipeline.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger("warehousex.etl.transformer")


class Transformer:
    """
    Configurable ETL transformer.

    config dict keys (all optional):
        rename       : {old_col: new_col}
        types        : {col: target_type}   target_type: int|float|str|datetime
        fill_nulls   : {col: fill_value}
        deduplicate  : [col1, col2, ...]  (subset) or True for all cols
        derive       : [{name: str, expr: str}, ...]
        aggregate    : {group_by: [...], agg: {col: func, ...}}
    """

    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
        self.rejected_records: List[Tuple[Any, str]] = []

    # ── Individual transforms ─────────────────────────────────────────────────

    def rename_columns(self, df: pd.DataFrame,
                       mapping: Dict[str, str]) -> pd.DataFrame:
        """Rename columns according to mapping dict."""
        existing = {k: v for k, v in mapping.items() if k in df.columns}
        df = df.rename(columns=existing)
        logger.debug("Renamed %d columns.", len(existing))
        return df

    def cast_types(self, df: pd.DataFrame,
                   type_map: Dict[str, str]) -> pd.DataFrame:
        """
        Cast columns to target types.
        Rows that fail casting for any column are logged as rejected
        but the column is coerced with NaN/NaT for those cells.
        """
        for col, target_type in type_map.items():
            if col not in df.columns:
                logger.warning("cast_types: column '%s' not found, skipping.", col)
                continue
            try:
                if target_type in ("int", "integer"):
                    df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int64")
                elif target_type in ("float", "double"):
                    df[col] = pd.to_numeric(df[col], errors="coerce")
                elif target_type in ("str", "string", "text"):
                    df[col] = df[col].astype(str)
                elif target_type in ("datetime", "date", "timestamp"):
                    df[col] = pd.to_datetime(df[col], errors="coerce")
                else:
                    df[col] = df[col].astype(target_type)
                logger.debug("Cast column '%s' to '%s'.", col, target_type)
            except Exception as exc:
                logger.error("cast_types failed for column '%s': %s", col, exc)
                for idx in df[df[col].isna()].index:
                    self.rejected_records.append((idx, f"Type cast error on column '{col}': {exc}"))
        return df

    def fill_nulls(self, df: pd.DataFrame,
                   fill_map: Dict[str, Any]) -> pd.DataFrame:
        """Fill null values per column using provided fill values."""
        for col, val in fill_map.items():
            if col in df.columns:
                df[col] = df[col].fillna(val)
        return df

    def deduplicate(self, df: pd.DataFrame,
                    subset: Optional[List[str]] = None) -> pd.DataFrame:
        """Remove duplicate rows, optionally based on a column subset."""
        before = len(df)
        df = df.drop_duplicates(subset=subset)
        dropped = before - len(df)
        if dropped:
            logger.debug("Deduplication: removed %d duplicate rows.", dropped)
        return df

    def derive_column(self, df: pd.DataFrame,
                      new_col: str, expression: str) -> pd.DataFrame:
        """
        Add a new column computed from `expression`.
        The expression is evaluated with pandas eval on the DataFrame.
        """
        try:
            df = df.copy()
            df[new_col] = df.eval(expression)
            logger.debug("Derived column '%s' via expr: %s", new_col, expression)
        except Exception as exc:
            logger.error("derive_column '%s' failed: %s", new_col, exc)
        return df

    def aggregate(self, df: pd.DataFrame,
                  group_by: List[str],
                  agg_map: Dict[str, str]) -> pd.DataFrame:
        """
        Group by `group_by` columns and apply aggregations.
        agg_map: {column: func}  where func is sum|count|mean|min|max.
        """
        if not group_by:
            raise ValueError("aggregate requires at least one group_by column.")
        try:
            result = df.groupby(group_by).agg(agg_map).reset_index()
            # Flatten multi-level column names if produced
            if isinstance(result.columns, pd.MultiIndex):
                result.columns = ["_".join(filter(None, c)) for c in result.columns]
            logger.debug("Aggregation on %s → %d rows", group_by, len(result))
            return result
        except Exception as exc:
            logger.error("aggregate failed: %s", exc)
            return df

    def validate_schema(self, df: pd.DataFrame,
                        expected_schema: Dict[str, str]) -> Tuple[bool, List[str]]:
        """
        Check that all expected columns exist with compatible dtypes.
        Returns (is_valid, [error_messages]).
        """
        errors: List[str] = []
        for col, expected_dtype in expected_schema.items():
            if col not in df.columns:
                errors.append(f"Missing column: '{col}'")
            else:
                actual = str(df[col].dtype)
                if expected_dtype == "int" and "int" not in actual:
                    errors.append(f"Column '{col}' expected int, got {actual}")
                elif expected_dtype == "float" and "float" not in actual:
                    errors.append(f"Column '{col}' expected float, got {actual}")
        return (len(errors) == 0), errors

    # ── Apply all configured transforms ───────────────────────────────────────

    def apply_all(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Run every transformation defined in self.config in order:
        rename → cast_types → fill_nulls → deduplicate → derive → aggregate.
        """
        if "rename" in self.config:
            df = self.rename_columns(df, self.config["rename"])

        if "types" in self.config:
            df = self.cast_types(df, self.config["types"])

        if "fill_nulls" in self.config:
            df = self.fill_nulls(df, self.config["fill_nulls"])

        if "deduplicate" in self.config:
            subset = self.config["deduplicate"]
            if isinstance(subset, bool) and subset:
                subset = None
            df = self.deduplicate(df, subset=subset)

        for derive_cfg in self.config.get("derive", []):
            df = self.derive_column(df, derive_cfg["name"], derive_cfg["expr"])

        if "aggregate" in self.config:
            agg_cfg = self.config["aggregate"]
            df = self.aggregate(df, agg_cfg["group_by"], agg_cfg["agg"])

        return df
