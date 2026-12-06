"""One hourly table per price area, and the features for the next-day CO2 model.

The forecast is issued every day at 18:00 Danish time for all hours of the next
Danish day. At that moment we know:

- Energinet's day-ahead wind and solar forecast (published at 18:00 for the next day),
- the day-ahead prices for the next day (the auction closes around noon),
- measured data up to roughly the current hour.

Lagged measurements are therefore taken at least 48 hours before the target hour:
for 23:00 tomorrow that is 23:00 yesterday, which is safely in the past at 18:00 today.
"""

from __future__ import annotations

import pandas as pd

TZ = "Europe/Copenhagen"
KEYS = ["time_utc", "price_area"]

# Smallest lag (hours) we may use: see the module docstring.
MIN_LAG = 48

FEATURES = [
    "area_dk2",
    "hour",
    "weekday",
    "month",
    "fc_offshore",
    "fc_onshore",
    "fc_solar",
    "fc_wind",
    "fc_wind_share",
    "price_eur_mwh",
    "co2_lag48",
    "co2_lag168",
    "co2_mean24_lag48",
    "cons_lag168",
    "thermal_lag48",
    "thermal_mean24_lag48",
    "fossil_lag48",
    "fossil_mean24_lag48",
    "coal_lag48",
    "coal_mean24_lag48",
]
TARGET = "co2"


def hourly_table(gen: pd.DataFrame, fc: pd.DataFrame, prices: pd.DataFrame) -> pd.DataFrame:
    """Join measurements, day-ahead forecasts and prices into one row per hour and area.

    Hours that only exist in the forecasts or prices (tomorrow) are kept, with NaN measurements.
    """
    measured = gen.rename(columns={"TimeUTC": "time_utc", "PriceArea": "price_area"})[
        KEYS + ["CO2PerkWh", "GrossCon", "OffshoreWindPower", "OnshoreWindPower", "SolarPower"]
    ].assign(
        thermal=gen[["FossilGas", "FossilHardCoal", "FossilOil", "Biomass", "Waste"]].sum(axis=1, min_count=1),
        fossil=gen[["FossilGas", "FossilHardCoal", "FossilOil"]].sum(axis=1, min_count=1),
        coal=gen["FossilHardCoal"],
    ).rename(columns={
        "CO2PerkWh": "co2", "GrossCon": "gross_con", "OffshoreWindPower": "offshore",
        "OnshoreWindPower": "onshore", "SolarPower": "solar",
    })

    forecasts = (
        fc.pivot_table(index=["HourUTC", "PriceArea"], columns="ForecastType",
                       values="ForecastDayAhead", aggfunc="mean")
        .rename(columns={"Offshore Wind": "fc_offshore", "Onshore Wind": "fc_onshore", "Solar": "fc_solar"})
        .rename_axis(index=KEYS, columns=None)
        .reset_index()
    )
    for col in ["fc_offshore", "fc_onshore", "fc_solar"]:
        if col not in forecasts:
            forecasts[col] = float("nan")

    table = (
        measured.merge(forecasts, on=KEYS, how="outer")
        .merge(prices[KEYS + ["price_eur_mwh"]], on=KEYS, how="outer")
        .sort_values(KEYS)
        .reset_index(drop=True)
    )
    table["time_local"] = table["time_utc"].dt.tz_convert(TZ)
    table["date_local"] = table["time_local"].dt.date
    return table


def _lag(table: pd.DataFrame, col: str, hours: int) -> pd.Series:
    """Value of `col` exactly `hours` before each row, matched on time (safe with gaps)."""
    src = table[KEYS + [col]].copy()
    src["time_utc"] = src["time_utc"] + pd.Timedelta(hours=hours)
    out = table[KEYS].merge(src, on=KEYS, how="left")[col]
    out.index = table.index
    return out


def add_features(table: pd.DataFrame) -> pd.DataFrame:
    """Add the model features (see FEATURES) to an hourly table."""
    t = table.copy()
    t["area_dk2"] = (t["price_area"] == "DK2").astype(int)
    t["hour"] = t["time_local"].dt.hour
    t["weekday"] = t["time_local"].dt.day_of_week
    t["month"] = t["time_local"].dt.month
    t["fc_wind"] = t["fc_offshore"] + t["fc_onshore"]

    t["co2_lag48"] = _lag(t, "co2", 48)
    t["co2_lag168"] = _lag(t, "co2", 168)
    t["cons_lag168"] = _lag(t, "gross_con", 168)

    # Thermal plants (coal, gas, biomass, waste) drive most of the CO2 and change slowly:
    # how much they ran two days ago is a strong hint for tomorrow.
    for col in ["co2", "thermal", "fossil", "coal"]:
        if col != "co2":
            t[f"{col}_lag48"] = _lag(t, col, 48)
        # Mean of the 24 hours ending at the lagged hour.
        mean24 = (
            t.set_index("time_utc").groupby("price_area")[col]
            .rolling("24h", min_periods=12).mean()
            .rename(f"{col}_mean24").reset_index()
        )
        t = t.merge(mean24, on=KEYS, how="left")
        t[f"{col}_mean24_lag48"] = _lag(t, f"{col}_mean24", 48)
        t = t.drop(columns=f"{col}_mean24")

    t["fc_wind_share"] = t["fc_wind"] / t["cons_lag168"]
    assert all(MIN_LAG <= int(c.split("lag")[1]) for c in FEATURES if "lag" in c)
    return t


def issue_time(target_date) -> pd.Timestamp:
    """When the forecast for a Danish date is issued: 18:00 Danish time the day before."""
    day_before = pd.Timestamp(target_date).date() - pd.Timedelta(days=1)
    return pd.Timestamp(f"{day_before} 18:00").tz_localize(TZ)
