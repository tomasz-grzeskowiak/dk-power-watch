"""Offline tests for features, the model split and the daily forecast, on synthetic data."""

import numpy as np
import pandas as pd
import pytest

from dkpower.features import FEATURES, MIN_LAG, add_features, hourly_table, issue_time
from dkpower.model import best_block, best_hours_skill, scores, years
from dkpower.due import due, forecast_days
from dkpower.predict import archive, best_hours, history, published, target_date

AREAS = ["DK1", "DK2"]


def synthetic(start="2026-01-01", days=20, forecast_days=1, seed=0):
    """Generation, forecasts and prices shaped like the stored data.

    Measurements cover `days` days; forecasts and prices run `forecast_days` longer.
    """
    rng = np.random.default_rng(seed)
    t0 = pd.Timestamp(start, tz="Europe/Copenhagen").tz_convert("UTC")
    measured = pd.date_range(t0, periods=24 * days, freq="h")
    future = pd.date_range(t0, periods=24 * (days + forecast_days), freq="h")

    gen = pd.DataFrame([
        {"TimeUTC": t, "PriceArea": a, "GrossCon": 2000.0, "OffshoreWindPower": rng.uniform(0, 1000),
         "OnshoreWindPower": rng.uniform(0, 1000), "SolarPower": rng.uniform(0, 300),
         "Biomass": 100.0, "Waste": 50.0, "FossilGas": rng.uniform(0, 200),
         "FossilHardCoal": rng.uniform(0, 200), "FossilOil": 1.0, "CO2PerkWh": rng.uniform(10, 200)}
        for t in measured for a in AREAS
    ])
    fc = pd.DataFrame([
        {"HourUTC": t, "PriceArea": a, "ForecastType": k, "ForecastDayAhead": rng.uniform(0, 1000)}
        for t in future for a in AREAS for k in ["Offshore Wind", "Onshore Wind", "Solar"]
    ])
    prices = pd.DataFrame([
        {"time_utc": t, "price_area": a, "price_eur_mwh": rng.uniform(-10, 300)}
        for t in future for a in AREAS
    ])
    return gen, fc, prices


def test_hourly_table_keeps_future_hours():
    gen, fc, prices = synthetic(days=10, forecast_days=1)
    table = hourly_table(gen, fc, prices)
    assert len(table) == 2 * 24 * 11
    tomorrow = table[table["date_local"] == pd.Timestamp("2026-01-11").date()]
    assert tomorrow["co2"].isna().all()
    assert tomorrow[["fc_offshore", "price_eur_mwh"]].notna().all().all()


def test_features_use_no_data_after_issue_time():
    """Changing everything measured after the issue time must not change any feature."""
    gen, fc, prices = synthetic(days=20, forecast_days=1)
    target = pd.Timestamp("2026-01-20").date()
    issued = issue_time(target).tz_convert("UTC")

    before = add_features(hourly_table(gen, fc, prices))

    tampered = gen.copy()
    late = tampered["TimeUTC"] >= issued
    cols = ["CO2PerkWh", "GrossCon", "FossilGas", "FossilHardCoal", "Biomass", "Waste", "FossilOil"]
    tampered.loc[late, cols] = 9999.0
    after = add_features(hourly_table(tampered, fc, prices))

    rows = before["date_local"] == target
    pd.testing.assert_frame_equal(
        before.loc[rows, FEATURES].reset_index(drop=True),
        after.loc[rows, FEATURES].reset_index(drop=True),
    )


def test_lags_are_long_enough():
    """At 18:00 the evening of today is not measured yet: the shortest lag is 48 hours."""
    assert MIN_LAG >= 48
    lags = [int(c.split("lag")[1]) for c in FEATURES if "lag" in c]
    assert lags and min(lags) >= MIN_LAG


def test_lag48_is_same_hour_two_days_earlier():
    gen, fc, prices = synthetic(days=5)
    f = add_features(hourly_table(gen, fc, prices)).set_index(["time_utc", "price_area"])
    t = pd.Timestamp("2026-01-04 10:00", tz="UTC")
    assert f.loc[(t, "DK1"), "co2_lag48"] == f.loc[(t - pd.Timedelta(hours=48), "DK1"), "co2"]


def test_issue_time_is_18_danish_time_the_day_before():
    assert issue_time("2026-12-07") == pd.Timestamp("2026-12-06 18:00", tz="Europe/Copenhagen")
    # Around the change to summer time the Danish clock still says 18:00.
    assert issue_time("2026-03-30").hour == 18
    assert issue_time("2026-03-30").tz_convert("UTC").hour == 16


def test_years_split_by_danish_calendar_year():
    t = pd.DataFrame({"time_utc": pd.to_datetime(["2024-12-31 22:30", "2024-12-31 23:30"], utc=True)})
    t["time_local"] = t["time_utc"].dt.tz_convert("Europe/Copenhagen")
    t["co2"] = [1.0, 2.0]
    assert years(t, 2025, 2025)["co2"].tolist() == [2.0]   # 00:30 Danish time on 1 January
    assert years(t, 2024, 2024)["co2"].tolist() == [1.0]


def test_scores_mae_per_area():
    frame = pd.DataFrame({"co2": [10.0, 20.0, 30.0, 40.0], "price_area": ["DK1", "DK1", "DK2", "DK2"]})
    s = scores(frame, {"perfect": frame["co2"].to_numpy(), "plus ten": frame["co2"].to_numpy() + 10})
    assert s.loc["perfect", "all"] == 0
    assert s.loc["plus ten", "DK1"] == pytest.approx(10)
    assert s.loc["plus ten", "DK2"] == pytest.approx(10)


def test_target_date_is_last_day_with_forecasts_and_prices():
    gen, fc, prices = synthetic(days=10, forecast_days=1)
    table = hourly_table(gen, fc, prices)
    assert target_date(table) == pd.Timestamp("2026-01-11").date()


def test_best_hours_in_time_order():
    day = pd.DataFrame({
        "time_utc": pd.date_range("2026-01-01", periods=5, freq="h", tz="UTC"),
        "x": [5.0, 1.0, 4.0, 0.0, 3.0],
    })
    day["time_local"] = day["time_utc"].dt.tz_convert("Europe/Copenhagen")
    assert best_hours(day, "x", n=2) == ["02:00", "04:00"]


def test_archive_never_overwrites_a_published_forecast(tmp_path):
    path = tmp_path / "predictions.csv"
    t = pd.to_datetime(["2026-01-01 00:00", "2026-01-01 01:00"], utc=True)
    first = pd.DataFrame({"time_utc": t, "price_area": "DK1",
                          "issued_utc": pd.Timestamp("2025-12-31 17:00", tz="UTC"),
                          "published_utc": pd.Timestamp("2025-12-31 17:20", tz="UTC"), "co2_pred": [10.0, 11.0]})
    archive(first, path)
    second = first.assign(co2_pred=[99.0, 99.0], published_utc=pd.Timestamp("2026-01-01 08:00", tz="UTC"))
    both = archive(second, path)
    assert both["co2_pred"].tolist() == [10.0, 11.0]
    assert (both["published_utc"] == pd.Timestamp("2025-12-31 17:20", tz="UTC")).all()
    assert forecast_days(path) == {pd.Timestamp("2026-01-01").date()}


def test_published_before_or_after_the_day_began():
    t = pd.to_datetime(["2026-01-01 23:00", "2026-01-02 00:00", "2026-01-02 23:00"], utc=True)   # 2, 2, 3 January
    at = pd.to_datetime(["2026-01-01 22:59", "2026-01-01 22:59", "2026-01-03 08:00"], utc=True)
    out = published(pd.DataFrame({"time_utc": t, "published_utc": at}))
    assert out == {"2026-01-02": {"utc": "2026-01-01T22:59:00Z", "in_time": True},
                   "2026-01-03": {"utc": "2026-01-03T08:00:00Z", "in_time": False}}


def test_due_from_18_danish_time():
    d = lambda s: pd.Timestamp(s).date()
    at = lambda s: pd.Timestamp(s, tz="Europe/Copenhagen").to_pydatetime()
    today = {d("2026-01-10")}
    assert not due(at("2026-01-10 17:59"), today)          # tomorrow cannot be forecast yet
    assert due(at("2026-01-10 18:00"), today)
    assert not due(at("2026-01-10 21:00"), today | {d("2026-01-11")})
    assert due(at("2026-01-11 09:00"), today)              # missed last evening: catch up
    assert due(at("2026-07-10 18:05"), {d("2026-07-10")})  # 16:05 UTC in summer


def test_history_has_every_day_hour_by_hour():
    gen, fc, prices = synthetic(days=10, forecast_days=1)
    table = hourly_table(gen, fc, prices)
    table["time_local"] = table["time_utc"].dt.tz_convert("Europe/Copenhagen")
    day = target_date(table)
    t = table[table["date_local"] == day]
    archived = t[["time_utc", "price_area"]].assign(co2_pred=50.0)

    days = history(table, archived, day, days=3)
    assert list(days) == ["2026-01-08", "2026-01-09", "2026-01-10", "2026-01-11"]
    tomorrow = days["2026-01-11"]["DK1"]
    assert len(tomorrow) == 24
    time, price, pred, actual = tomorrow[0]
    assert time == "00:00" and price is not None and pred == 50.0 and actual is None
    past = days["2026-01-08"]["DK2"][5]
    assert past[2] is None and past[3] is not None   # measured, but no forecast was archived


def test_best_block_is_first_hour_of_lowest_three():
    assert best_block(pd.Series([5.0, 5, 1, 1, 1, 5, 5]), 3) == 2


def test_best_hours_skill():
    co2 = [100.0] * 24
    co2[10:13] = [10.0, 10.0, 10.0]                          # truly best block 10:00-13:00
    day = pd.DataFrame({"time_utc": pd.date_range("2026-01-01", periods=24, freq="h", tz="UTC"),
                        "price_area": "DK1", "date_local": pd.Timestamp("2026-01-01").date(), "co2": co2})
    assert best_hours_skill(day, day["co2"])["DK1"] == {"saving": 100.0, "right": 100.0, "days": 1}
    shifted = day["co2"].shift(1, fill_value=100.0)          # picks 11:00-14:00: 2 of 3 hours right
    skill = best_hours_skill(day, shifted)["DK1"]
    assert skill["right"] == 100.0 and 0 < skill["saving"] < 100
    wrong = pd.Series([100.0] * 24)
    wrong[0:3] = 0.0                                         # picks 00:00-03:00, worse than average
    assert best_hours_skill(day, wrong)["DK1"] == {"saving": -14.3, "right": 0.0, "days": 1}
