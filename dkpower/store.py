"""Raw data on disk: one CSV per dataset per month (by UTC time).

    data/raw/GenerationProdTypeExchange/2025-01.csv

CSV keeps the files readable on GitHub and the daily diffs small.
New records replace old ones with the same keys, so re-downloading the last
days picks up corrected versions without creating duplicates.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import pandas as pd

from .datasets import Dataset

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"
TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def records_to_frame(records: Iterable[dict], ds: Dataset) -> pd.DataFrame:
    """API records -> DataFrame with our columns and a UTC-aware time column."""
    df = pd.DataFrame.from_records(list(records), columns=list(ds.columns))
    df[ds.time_col] = pd.to_datetime(df[ds.time_col], utc=True)
    return df


def _month_files(ds: Dataset, data_dir: Path) -> list[Path]:
    return sorted((data_dir / ds.name).glob("*.csv"))


def _read(path: Path, ds: Dataset) -> pd.DataFrame:
    df = pd.read_csv(path)
    df[ds.time_col] = pd.to_datetime(df[ds.time_col], utc=True)
    return df


def save(df: pd.DataFrame, ds: Dataset, data_dir: Path = DATA_DIR) -> list[Path]:
    """Merge `df` into the monthly files. Returns the files that were written."""
    if df.empty:
        return []
    written = []
    months = df[ds.time_col].dt.tz_convert(None).dt.to_period("M")
    for month, part in df.groupby(months):
        path = data_dir / ds.name / f"{month}.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            part = pd.concat([_read(path, ds), part], ignore_index=True)
        part = (
            part.drop_duplicates(subset=list(ds.keys), keep="last")
            .sort_values(list(ds.keys))
            .reset_index(drop=True)
        )
        part.to_csv(path, index=False, date_format=TIME_FORMAT, float_format="%.3f")
        written.append(path)
    return written


def load(
    ds: Dataset,
    start: str | pd.Timestamp | None = None,
    end: str | pd.Timestamp | None = None,
    data_dir: Path = DATA_DIR,
) -> pd.DataFrame:
    """All stored rows of a dataset, optionally between start (incl.) and end (excl.), in UTC."""
    files = _month_files(ds, data_dir)
    if not files:
        return pd.DataFrame(columns=list(ds.columns))
    df = pd.concat([_read(p, ds) for p in files], ignore_index=True)
    if start is not None:
        df = df[df[ds.time_col] >= pd.Timestamp(start, tz="UTC")]
    if end is not None:
        df = df[df[ds.time_col] < pd.Timestamp(end, tz="UTC")]
    return df.sort_values(list(ds.keys)).reset_index(drop=True)
