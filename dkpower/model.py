"""Next-day CO2 model: a time-based split, two naive baselines and gradient boosting.

    python -m dkpower.model      # evaluate and write reports/evaluation.json

Split by Danish calendar year, never at random: validate on 2025, test on 2026
(up to the last measured day). The model is always trained on the TRAIN_YEARS years
just before the year it predicts, because the Danish power system changes fast
(coal phase-out, new wind and solar): older years teach the model a system that no
longer exists. The window length was chosen on the validation year only; the test
year is looked at once, at the end.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance

from .datasets import FORECASTS, GENERATION
from .features import FEATURES, TARGET, add_features, hourly_table, issue_time
from .prices import load_hourly_prices
from .store import DATA_DIR, load

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "reports" / "evaluation.json"

VALIDATION_YEAR = 2025
TEST_YEAR = 2026
TRAIN_YEARS = 2          # chosen on the validation year, see evaluate()
WINDOWS = [1, 2, 3, 5]   # training window lengths (years) compared on validation

# Naive forecasts that need no model, using only values known at issue time.
BASELINES = {
    "same hour 2 days earlier": "co2_lag48",
    "same hour 1 week earlier": "co2_lag168",
}


def load_features(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    """All hours with their features (including future hours without a measured target)."""
    table = hourly_table(load(GENERATION, data_dir=data_dir), load(FORECASTS, data_dir=data_dir),
                         load_hourly_prices(data_dir))
    return add_features(table)


def years(frame: pd.DataFrame, first: int, last: int) -> pd.DataFrame:
    """Rows from Danish years first..last (inclusive) that have a measured target."""
    year = frame["time_local"].dt.year
    return frame[year.between(first, last) & frame[TARGET].notna()]


def make_model() -> HistGradientBoostingRegressor:
    """Gradient boosting trained on absolute error, since we report MAE."""
    return HistGradientBoostingRegressor(
        loss="absolute_error",
        learning_rate=0.05,
        max_iter=600,
        max_leaf_nodes=31,
        min_samples_leaf=40,
        categorical_features=["area_dk2", "weekday"],
        random_state=0,
    )


def fit(frame: pd.DataFrame) -> HistGradientBoostingRegressor:
    model = make_model()
    model.fit(frame[FEATURES], frame[TARGET])
    return model


def mae(y_true: pd.Series, y_pred: pd.Series | np.ndarray) -> float:
    err = (pd.Series(np.asarray(y_pred), index=y_true.index) - y_true).abs()
    return float(err.mean())


def scores(frame: pd.DataFrame, predictions: dict[str, np.ndarray]) -> pd.DataFrame:
    """MAE per method and price area (g CO2/kWh), plus both areas together."""
    rows = []
    for method, pred in predictions.items():
        pred = pd.Series(np.asarray(pred), index=frame.index)
        ok = pred.notna() & frame[TARGET].notna()
        row = {"method": method, "all": mae(frame.loc[ok, TARGET], pred[ok])}
        for area, g in frame[ok].groupby("price_area"):
            row[area] = mae(g[TARGET], pred[g.index])
        rows.append(row)
    return pd.DataFrame(rows).set_index("method")


def best_block(values: pd.Series, hours: int = 3) -> int:
    """Position of the first hour of the `hours` hours in a row with the lowest mean."""
    return int(np.nanargmin(values.rolling(hours).mean().to_numpy())) - hours + 1


def best_hours_skill(frame: pd.DataFrame, pred, hours: int = 3) -> dict:
    """How useful a forecast is for picking the best `hours` hours in a row of each day.

    Per area, over all complete days:
    saving: share of the possible CO2 saving (best block against the day's average)
            that you get by using power in the block the forecast picks, in per cent;
    right:  per cent of days where that block overlaps the truly best one by at least
            hours - 1 hours;
    days:   number of days used.
    The dashboard computes the same for its live record (site/index.html).
    """
    frame = frame.assign(pred=np.asarray(pred)).dropna(subset=["pred", TARGET])
    out = {}
    for area, g in frame.groupby("price_area"):
        got = possible = right = days = 0
        for _, day in g.groupby("date_local"):
            if len(day) < 20:
                continue
            day = day.sort_values("time_utc")
            ours, best = best_block(day["pred"], hours), best_block(day[TARGET], hours)
            block = day[TARGET].rolling(hours).mean().to_numpy()
            got += day[TARGET].mean() - block[ours + hours - 1]
            possible += day[TARGET].mean() - block[best + hours - 1]
            right += abs(ours - best) <= 1
            days += 1
        out[area] = {"saving": round(100 * got / possible, 1) if possible else None,
                     "right": round(100 * right / days, 1) if days else None, "days": days}
    return out


def retrained_weekly(frame: pd.DataFrame, rows: pd.DataFrame) -> pd.Series:
    """Predict `rows` the way the daily job works: retrain often on the last TRAIN_YEARS years.

    The model is retrained every Monday on all measurements known by 18:00 the day before
    (Sunday), and that model predicts the whole week. The daily job retrains every day,
    so this is a slightly pessimistic copy of it.
    """
    known = frame[frame[TARGET].notna()]
    pred = pd.Series(np.nan, index=rows.index)
    week = rows["time_local"].dt.tz_localize(None).dt.to_period("W-SUN")
    for period, part in rows.groupby(week):
        issued = issue_time(part["time_local"].min())
        train = known[(known["time_utc"] < issued)
                      & (known["time_utc"] >= issued - pd.DateOffset(years=TRAIN_YEARS))]
        pred[part.index] = fit(train).predict(part[FEATURES])
    return pred


def evaluate(frame: pd.DataFrame) -> dict:
    """Choose the training window on validation, then score baselines and model on test."""
    val = years(frame, VALIDATION_YEAR, VALIDATION_YEAR)
    test = years(frame, TEST_YEAR, TEST_YEAR)

    window_mae = {}
    for n in WINDOWS:
        m = fit(years(frame, VALIDATION_YEAR - n, VALIDATION_YEAR - 1))
        window_mae[f"{n} year{'s' if n > 1 else ''}"] = round(mae(val[TARGET], m.predict(val[FEATURES])), 1)

    train = years(frame, VALIDATION_YEAR - TRAIN_YEARS, VALIDATION_YEAR - 1)
    model = fit(train)
    val_pred = {name: val[col] for name, col in BASELINES.items()}
    val_pred["gradient boosting"] = model.predict(val[FEATURES])
    val_pred["gradient boosting, retrained weekly"] = retrained_weekly(frame, val)
    val_scores = scores(val, val_pred)

    importance = permutation_importance(
        model, val[FEATURES], val[TARGET], scoring="neg_mean_absolute_error",
        n_repeats=3, random_state=0,
    )
    importance = (
        pd.Series(importance.importances_mean, index=FEATURES).sort_values(ascending=False).round(2)
    )

    final_train = years(frame, TEST_YEAR - TRAIN_YEARS, TEST_YEAR - 1)
    final = fit(final_train)
    test_pred = {name: test[col] for name, col in BASELINES.items()}
    test_pred["gradient boosting"] = final.predict(test[FEATURES])
    test_pred["gradient boosting, retrained weekly"] = retrained_weekly(frame, test)
    test_scores = scores(test, test_pred)

    return {
        "periods": {
            name: [str(part["date_local"].min()), str(part["date_local"].max())]
            for name, part in [("train for validation", train), ("validation", val),
                               ("train for test", final_train), ("test", test)]
        },
        "rows": {"validation": len(val), "test": len(test)},
        "validation_mae_by_training_window": window_mae,
        "mean_co2": {"validation": round(float(val[TARGET].mean()), 1), "test": round(float(test[TARGET].mean()), 1)},
        "validation_mae": val_scores.round(1).to_dict(orient="index"),
        "test_mae": test_scores.round(1).to_dict(orient="index"),
        "test_best_hours": {
            name: best_hours_skill(test, test_pred[name])
            for name in ["same hour 2 days earlier", "gradient boosting, retrained weekly"]
        },
        "permutation_importance": importance.to_dict(),
    }


def main() -> None:
    result = evaluate(load_features())
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
