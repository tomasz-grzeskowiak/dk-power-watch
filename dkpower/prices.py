"""One hourly price series per price area, across the 2025 change of datasets.

Until 2025-09-30 Energinet published hourly spot prices (Elspotprices).
From 2025-10-01 the day-ahead market moved to 15-minute prices (DayAheadPrices).
For hourly analysis we take the mean of the four quarter-hours in each hour.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .datasets import DAY_AHEAD_PRICES, SPOT_PRICES_OLD
from .store import DATA_DIR, load

# 2025-10-01 00:00 Danish time (CEST, UTC+2) in UTC.
CUTOVER = pd.Timestamp("2025-09-30 22:00", tz="UTC")

COLUMNS = ["time_utc", "price_area", "price_dkk_mwh", "price_eur_mwh"]


def hourly_prices(old: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """Combine hourly Elspotprices and 15-minute DayAheadPrices into one hourly table."""
    old = old.rename(columns={
        "HourUTC": "time_utc", "PriceArea": "price_area",
        "SpotPriceDKK": "price_dkk_mwh", "SpotPriceEUR": "price_eur_mwh",
    })
    new = new.rename(columns={
        "TimeUTC": "time_utc", "PriceArea": "price_area",
        "DayAheadPriceDKK": "price_dkk_mwh", "DayAheadPriceEUR": "price_eur_mwh",
    })
    if not new.empty:
        new = new.assign(time_utc=new["time_utc"].dt.floor("h"))
        new = new.groupby(["time_utc", "price_area"], as_index=False)[
            ["price_dkk_mwh", "price_eur_mwh"]
        ].mean()

    parts = [
        old.loc[old["time_utc"] < CUTOVER, COLUMNS] if not old.empty else None,
        new.loc[new["time_utc"] >= CUTOVER, COLUMNS] if not new.empty else None,
    ]
    parts = [p for p in parts if p is not None and not p.empty]
    if not parts:
        return pd.DataFrame(columns=COLUMNS)
    return (
        pd.concat(parts, ignore_index=True)
        .sort_values(["time_utc", "price_area"])
        .reset_index(drop=True)
    )


def load_hourly_prices(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    """Hourly prices for DK1 and DK2 from the stored raw data."""
    return hourly_prices(load(SPOT_PRICES_OLD, data_dir=data_dir), load(DAY_AHEAD_PRICES, data_dir=data_dir))
