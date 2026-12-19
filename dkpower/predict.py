"""Forecast tomorrow's CO2 per hour and write the data for the dashboard.

    python -m dkpower.predict

Run after 18:00 Danish time, when Energinet has published the day-ahead wind and
solar forecast for tomorrow. It

1. trains the model on the last TRAIN_YEARS years of measured data,
2. predicts every hour of the next Danish day that has forecasts and prices,
3. appends that forecast to data/predictions.csv (the record of what we said): issued_utc is
   the cut-off of the data it uses (18:00 Danish time), published_utc when it was really made,
4. writes site/data/latest.json for the dashboard: today and tomorrow per hour,
   the greenest and cheapest hours, and how good past forecasts were.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .features import FEATURES, KEYS, TARGET, TZ, issue_time
from .model import REPORT, TRAIN_YEARS, fit, load_features
from .store import DATA_DIR

ROOT = Path(__file__).resolve().parent.parent
PREDICTIONS = ROOT / "data" / "predictions.csv"
SITE_DATA = ROOT / "site" / "data" / "latest.json"

BEST_HOURS = 3        # how many hours to highlight as greenest / cheapest
QUALITY_DAYS = 30     # how many days of past forecasts the dashboard shows
HISTORY_DAYS = 30     # how many past days the dashboard can show hour by hour


def target_date(frame: pd.DataFrame):
    """The last Danish day for which both areas have forecasts and prices for every hour."""
    ready = frame.dropna(subset=["fc_offshore", "fc_onshore", "fc_solar", "price_eur_mwh"])
    hours = ready.groupby(["date_local", "price_area"]).size().unstack()
    full = hours[(hours >= 23).all(axis=1)]  # 23 hours on the spring DST day
    if full.empty:
        raise RuntimeError("no day with complete forecasts and prices")
    return full.index.max()


def forecast(frame: pd.DataFrame, day) -> pd.DataFrame:
    """Train on measured data known at issue time and predict all hours of `day`."""
    issued = issue_time(day)
    known = frame[(frame["time_utc"] < issued) & frame[TARGET].notna()]
    train = known[known["time_utc"] >= issued - pd.DateOffset(years=TRAIN_YEARS)]
    model = fit(train)

    rows = frame[frame["date_local"] == day].dropna(subset=["fc_offshore", "fc_onshore", "fc_solar"])
    out = rows[KEYS].copy()
    out["issued_utc"] = issued.tz_convert("UTC")
    out["co2_pred"] = np.clip(model.predict(rows[FEATURES]), 0, None).round(1)
    return out.reset_index(drop=True)


def archive(new: pd.DataFrame, path: Path = PREDICTIONS) -> pd.DataFrame:
    """Add a forecast to the archive. A forecast that is already there is never changed."""
    if path.exists():
        old = pd.read_csv(path, parse_dates=["time_utc", "issued_utc", "published_utc"])
        both = pd.concat([old, new], ignore_index=True).drop_duplicates(subset=KEYS, keep="first")
    else:
        both = new
    both = both.sort_values(KEYS).reset_index(drop=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    both.to_csv(path, index=False, date_format="%Y-%m-%dT%H:%M:%SZ")
    return both


def published(archived: pd.DataFrame) -> dict:
    """When the forecast for each day was published, and whether that was before the day began."""
    out = {}
    local = archived["time_utc"].dt.tz_convert(TZ)
    for day, g in archived.groupby(local.dt.date):
        at = g["published_utc"].min()
        out[str(day)] = {"utc": at.strftime("%Y-%m-%dT%H:%M:%SZ"), "in_time": bool(at < g["time_utc"].min())}
    return out


def best_hours(day: pd.DataFrame, col: str, n: int = BEST_HOURS) -> list[str]:
    """Local start times ("HH:00") of the n lowest values of `col`, in time order."""
    lowest = day.nsmallest(n, col).sort_values("time_utc")
    return [t.strftime("%H:%M") for t in lowest["time_local"]]


def quality(frame: pd.DataFrame, archived: pd.DataFrame, days: int = QUALITY_DAYS) -> list[dict]:
    """Daily MAE of our archived forecasts and of the naive 'two days earlier' forecast."""
    joined = archived.merge(frame[KEYS + ["date_local", TARGET, "co2_lag48"]], on=KEYS, how="inner")
    joined = joined.dropna(subset=[TARGET])
    out = []
    for (day, area), g in joined.groupby(["date_local", "price_area"]):
        if len(g) < 20:  # skip days that are not measured yet
            continue
        out.append({
            "date": str(day), "area": area,
            "model_mae": round(float((g["co2_pred"] - g[TARGET]).abs().mean()), 1),
            "naive_mae": round(float((g["co2_lag48"] - g[TARGET]).abs().mean()), 1),
        })
    dates = sorted({r["date"] for r in out})[-days:]
    return [r for r in out if r["date"] in dates]


def _hours(frame: pd.DataFrame, archived: pd.DataFrame, day, area: str) -> list[dict]:
    rows = frame[(frame["date_local"] == day) & (frame["price_area"] == area)]
    rows = rows.merge(archived[KEYS + ["co2_pred"]], on=KEYS, how="left")
    return [
        {
            "time": r.time_local.strftime("%H:%M"),
            "price_eur_mwh": None if pd.isna(r.price_eur_mwh) else round(float(r.price_eur_mwh), 1),
            "co2_pred": None if pd.isna(r.co2_pred) else float(r.co2_pred),
            "co2_actual": None if pd.isna(r.co2) else round(float(r.co2), 1),
        }
        for r in rows.itertuples()
    ]


def history(frame: pd.DataFrame, archived: pd.DataFrame, day, days: int = HISTORY_DAYS) -> dict:
    """Hour by hour for the `days` days before `day` and `day` itself, per area.

    Each hour is [time, price, our forecast, measured]; missing values are null.
    """
    first = day - pd.Timedelta(days=days)
    rows = frame[(frame["date_local"] >= first) & (frame["date_local"] <= day)]
    rows = rows.merge(archived[KEYS + ["co2_pred"]], on=KEYS, how="left").sort_values("time_utc")

    def num(v):
        return None if pd.isna(v) else round(float(v), 1)

    out: dict = {}
    for (date, area), g in rows.groupby(["date_local", "price_area"]):
        out.setdefault(str(date), {})[area] = [
            [r.time_local.strftime("%H:%M"), num(r.price_eur_mwh), num(r.co2_pred), num(r.co2)]
            for r in g.itertuples()
        ]
    return out


def site_data(frame: pd.DataFrame, archived: pd.DataFrame, day) -> dict:
    """Everything the dashboard shows, as plain JSON."""
    today = day - pd.Timedelta(days=1)
    tomorrow_rows = frame[frame["date_local"] == day].merge(archived[KEYS + ["co2_pred"]], on=KEYS)
    measured = frame.dropna(subset=[TARGET])
    evaluation = json.loads(REPORT.read_text(encoding="utf-8")) if REPORT.exists() else None

    areas = {}
    for area in ["DK1", "DK2"]:
        t = tomorrow_rows[tomorrow_rows["price_area"] == area]
        areas[area] = {
            "today": _hours(frame, archived, today, area),
            "tomorrow": _hours(frame, archived, day, area),
            "greenest": best_hours(t, "co2_pred"),
            "cheapest": best_hours(t, "price_eur_mwh"),
        }
    return {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "today": str(today),
        "tomorrow": str(day),
        "measured_until_utc": measured["time_utc"].max().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "areas": areas,
        "days": history(frame, archived, day),
        "published": published(archived),
        "quality": quality(frame, archived),
        "evaluation": evaluation,
    }


def main(data_dir: Path = DATA_DIR) -> None:
    frame = load_features(data_dir)
    frame["time_local"] = frame["time_utc"].dt.tz_convert(TZ)
    day = target_date(frame)
    new = forecast(frame, day)
    new.insert(3, "published_utc", pd.Timestamp.now("UTC").floor("s"))
    archived = archive(new)
    data = site_data(frame, archived, day)
    SITE_DATA.parent.mkdir(parents=True, exist_ok=True)
    SITE_DATA.write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")
    for area, a in data["areas"].items():
        print(f"{area} {day}: greenest {', '.join(a['greenest'])}; cheapest {', '.join(a['cheapest'])}")
    print(f"wrote {SITE_DATA.relative_to(ROOT)} and {PREDICTIONS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
