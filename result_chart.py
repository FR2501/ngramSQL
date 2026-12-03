from __future__ import annotations
from typing import Optional, Tuple

import pandas as pd


def build_chart_dataframe(df: pd.DataFrame) -> Tuple[Optional[pd.DataFrame], Optional[str]]:

    year_col = _find_year_column(df)
    if year_col is None:
        return None, None

    numeric_cols = [c for c in df.columns if c != year_col and pd.api.types.is_numeric_dtype(df[c])]
    if not numeric_cols:
        return None, None

    other_cols = [c for c in df.columns if c != year_col and c not in numeric_cols]
    has_duplicate_years = df[year_col].duplicated().any()

    if not has_duplicate_years:
        chart_df = df.set_index(year_col)[numeric_cols].sort_index()
        return chart_df, None

    # If duplicate years exist and there is exactly one additional column:
    # Group by that column.
    if len(other_cols) == 1 and len(numeric_cols) == 1:
        group_col = other_cols[0]
        value_col = numeric_cols[0]

        group_key = df[group_col].apply(lambda v: str(v) if isinstance(v, list) else v)

        try:
            pivoted = (
                df.assign(**{group_col: group_key})
                .pivot(index=year_col, columns=group_col, values=value_col)
                .sort_index()
            )
        except Exception:
            return None, "Auto-plot failed: duplicate years, grouping column did not pivot."

        return pivoted, None

    return None, "Auto-plot failed: duplicate years with multiple possible grouping columns."


def _find_year_column(df: pd.DataFrame) -> Optional[str]:
    for col in df.columns:
        if str(col).lower() == "year":
            return col
        
    return None