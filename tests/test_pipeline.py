"""Offline tests: no network, fake API answers shaped like the real ones."""

from datetime import date

import pandas as pd
import pytest

from dkpower import api
from dkpower.datasets import DAY_AHEAD_PRICES, GENERATION, SPOT_PRICES_OLD
from dkpower.prices import CUTOVER, hourly_prices
from dkpower.store import load, records_to_frame, save
from dkpower.update import month_windows, update, year_windows


class FakeResponse:
    def __init__(self, status, payload=None, text="", headers=None):
        self.status_code = status
        self._payload = payload or {}
        self.text = text
        self.headers = headers or {}

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params))
        return self.responses.pop(0)


def gen_record(time, area, wind=100.0, version="Initial"):
    return {"TimeUTC": time, "PriceArea": area, "Version": version, "GrossCon": 1000.0,
            "OffshoreWindPower": wind, "OnshoreWindPower": wind, "SolarPower": 0.0,
            "Biomass": 0, "Biogas": 0, "Waste": 0, "FossilGas": 0, "FossilOil": 0, "FossilHardCoal": 0,
            "ExchangeGreatBelt": 0, "ExchangeGermany": 0, "ExchangeSweden": 0, "ExchangeNorway": 0,
            "ExchangeNetherlands": 0, "ExchangeGreatBritain": 0, "CO2PerkWh": 120.0}


# --- api -------------------------------------------------------------------

def test_fetch_builds_query_and_returns_records():
    session = FakeSession([FakeResponse(200, {"total": 1, "records": [{"a": 1}]})])
    out = api.fetch_records("CO2Emis", "2025-01-01", "2025-02-01", columns=("a", "b"),
                            filter={"PriceArea": ["DK1"]}, session=session, sleep=lambda s: None)
    assert out == [{"a": 1}]
    url, params = session.calls[0]
    assert url.endswith("/dataset/CO2Emis")
    assert params == {"start": "2025-01-01", "end": "2025-02-01", "limit": 0,
                      "columns": "a,b", "filter": '{"PriceArea":["DK1"]}'}


def test_fetch_waits_and_retries_on_429():
    waits = []
    session = FakeSession([
        FakeResponse(429, text="Too many requests. Try again in 7 seconds."),
        FakeResponse(200, {"records": [{"ok": True}]}),
    ])
    out = api.fetch_records("X", "a", "b", session=session, sleep=waits.append, pause=0, log=lambda m: None)
    assert out == [{"ok": True}]
    assert waits[0] == 7


def test_fetch_raises_on_client_error():
    session = FakeSession([FakeResponse(400, text="bad filter")])
    with pytest.raises(api.ApiError):
        api.fetch_records("X", "a", "b", session=session, sleep=lambda s: None)


# --- update ----------------------------------------------------------------

def test_month_windows_split_at_month_boundaries():
    assert list(month_windows(date(2025, 1, 20), date(2025, 3, 5))) == [
        (date(2025, 1, 20), date(2025, 2, 1)),
        (date(2025, 2, 1), date(2025, 3, 1)),
        (date(2025, 3, 1), date(2025, 3, 5)),
    ]


def test_year_windows_split_at_year_boundaries():
    assert list(year_windows(date(2024, 6, 1), date(2026, 3, 1))) == [
        (date(2024, 6, 1), date(2025, 1, 1)),
        (date(2025, 1, 1), date(2026, 1, 1)),
        (date(2026, 1, 1), date(2026, 3, 1)),
    ]


def test_update_respects_dataset_dates(tmp_path):
    calls = []

    def fake_fetch(name, start, end, **kwargs):
        calls.append((name, start, end))
        return []

    update([SPOT_PRICES_OLD, DAY_AHEAD_PRICES], date(2025, 9, 20), date(2025, 10, 10),
           fetch=fake_fetch, data_dir=tmp_path, chunk="month", log=lambda m: None)
    assert ("Elspotprices", "2025-09-20", "2025-10-01") in calls
    assert ("DayAheadPrices", "2025-10-01", "2025-10-10") in calls
    assert all(not (n == "Elspotprices" and s >= "2025-10-01") for n, s, _ in calls)


# --- store -----------------------------------------------------------------

def test_save_merges_and_keeps_newest_version(tmp_path):
    first = records_to_frame([gen_record("2025-01-31T23:00:00", "DK1", version="Initial"),
                              gen_record("2025-02-01T00:00:00", "DK1")], GENERATION)
    save(first, GENERATION, data_dir=tmp_path)
    assert sorted(p.name for p in (tmp_path / GENERATION.name).glob("*.csv")) == ["2025-01.csv", "2025-02.csv"]

    newer = records_to_frame([gen_record("2025-01-31T23:00:00", "DK1", wind=250.0, version="Preliminary")], GENERATION)
    save(newer, GENERATION, data_dir=tmp_path)

    df = load(GENERATION, data_dir=tmp_path)
    assert len(df) == 2
    row = df[df["TimeUTC"] == pd.Timestamp("2025-01-31 23:00", tz="UTC")].iloc[0]
    assert row["Version"] == "Preliminary" and row["OffshoreWindPower"] == 250.0
    assert str(df["TimeUTC"].dt.tz) == "UTC"


def test_load_filters_by_time(tmp_path):
    recs = [gen_record(f"2025-03-01T{h:02d}:00:00", "DK2") for h in range(6)]
    save(records_to_frame(recs, GENERATION), GENERATION, data_dir=tmp_path)
    df = load(GENERATION, start="2025-03-01 02:00", end="2025-03-01 04:00", data_dir=tmp_path)
    assert list(df["TimeUTC"].dt.hour) == [2, 3]


# --- prices ----------------------------------------------------------------

def test_hourly_prices_switch_datasets_at_cutover():
    old = records_to_frame([
        {"HourUTC": "2025-09-30T21:00:00", "PriceArea": "DK1", "SpotPriceDKK": 500, "SpotPriceEUR": 67},
        {"HourUTC": "2025-09-30T22:00:00", "PriceArea": "DK1", "SpotPriceDKK": 999, "SpotPriceEUR": 134},
    ], SPOT_PRICES_OLD)
    new = records_to_frame([
        {"TimeUTC": f"2025-09-30T22:{m:02d}:00", "PriceArea": "DK1", "DayAheadPriceDKK": p, "DayAheadPriceEUR": p / 7.46}
        for m, p in [(0, 400), (15, 420), (30, 440), (45, 460)]
    ], DAY_AHEAD_PRICES)

    out = hourly_prices(old, new)
    assert list(out["time_utc"]) == [CUTOVER - pd.Timedelta(hours=1), CUTOVER]
    assert out["price_dkk_mwh"].tolist() == [500, 430]  # old hour kept, new hour = mean of quarters
