"""The Energi Data Service datasets this project uses.

Each dataset is described once here, so the fetcher, the storage and the
notebooks all agree on names, keys and columns.

Docs: https://www.energidataservice.dk  (data licence: CC BY 4.0,
"Source: Energinet (www.energidataservice.dk)")
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

# Only the two Danish bidding zones: DK1 = west of the Great Belt, DK2 = east.
DK_AREAS = {"PriceArea": ["DK1", "DK2"]}


@dataclass(frozen=True)
class Dataset:
    name: str                      # dataset name in the API URL
    time_col: str                  # UTC timestamp column
    keys: tuple[str, ...]          # columns that identify one row
    columns: tuple[str, ...]       # columns we download and keep
    filter: dict = field(default_factory=dict)
    first: date | None = None      # no data we need before this (Danish date)
    last: date | None = None       # dataset not updated from this date (exclusive)


# Hourly production per type, exchange, consumption and CO2 per kWh, from 2015.
# Shows the best available version per hour: Initial -> Preliminary (about a month later) -> Final (after the year ends).
GENERATION = Dataset(
    name="GenerationProdTypeExchange",
    time_col="TimeUTC",
    keys=("TimeUTC", "PriceArea"),
    columns=(
        "TimeUTC", "PriceArea", "Version",
        "GrossCon",
        "OffshoreWindPower", "OnshoreWindPower", "SolarPower",
        "Biomass", "Biogas", "Waste", "FossilGas", "FossilOil", "FossilHardCoal",
        "ExchangeGreatBelt", "ExchangeGermany", "ExchangeSweden",
        "ExchangeNorway", "ExchangeNetherlands", "ExchangeGreatBritain",
        "CO2PerkWh",
    ),
    filter=DK_AREAS,
)

# Energinet's own hourly forecasts for wind and solar (ForecastType: Solar,
# Offshore Wind, Onshore Wind). ForecastDayAhead is published at 18:00 the day before.
FORECASTS = Dataset(
    name="Forecasts_Hour",
    time_col="HourUTC",
    keys=("HourUTC", "PriceArea", "ForecastType"),
    columns=("HourUTC", "PriceArea", "ForecastType", "ForecastDayAhead", "ForecastIntraday"),
    filter=DK_AREAS,
)

# Hourly day-ahead (spot) prices. Discontinued: no data after 2025-09-30.
SPOT_PRICES_OLD = Dataset(
    name="Elspotprices",
    time_col="HourUTC",
    keys=("HourUTC", "PriceArea"),
    columns=("HourUTC", "PriceArea", "SpotPriceDKK", "SpotPriceEUR"),
    filter=DK_AREAS,
    last=date(2025, 10, 1),
)

# Day-ahead prices in 15-minute resolution, replacing Elspotprices from 2025-10-01.
DAY_AHEAD_PRICES = Dataset(
    name="DayAheadPrices",
    time_col="TimeUTC",
    keys=("TimeUTC", "PriceArea"),
    columns=("TimeUTC", "PriceArea", "DayAheadPriceDKK", "DayAheadPriceEUR"),
    filter=DK_AREAS,
    first=date(2025, 10, 1),
)

ALL = (GENERATION, FORECASTS, SPOT_PRICES_OLD, DAY_AHEAD_PRICES)
BY_NAME = {ds.name: ds for ds in ALL}
