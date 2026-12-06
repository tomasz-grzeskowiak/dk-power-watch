# Danish Power Watch

When is Danish electricity greenest and cheapest, and can we predict it a day ahead?

A data project on open data from Energinet, the Danish transmission system operator: wind and solar production, consumption, exchange with neighbouring countries, CO2 per kWh and day-ahead prices for the two Danish price areas, DK1 (west) and DK2 (east).

**Live dashboard:** [tomasz-grzeskowiak.github.io/dk-power-watch](https://tomasz-grzeskowiak.github.io/dk-power-watch/): the best hours to use power tomorrow, CO2 and price hour by hour for any of the last 30 days, and a 30-day heat map. Updated every evening.

[![Tests](https://github.com/tomasz-grzeskowiak/dk-power-watch/actions/workflows/tests.yml/badge.svg)](https://github.com/tomasz-grzeskowiak/dk-power-watch/actions/workflows/tests.yml)
[![Update data](https://github.com/tomasz-grzeskowiak/dk-power-watch/actions/workflows/update-data.yml/badge.svg)](https://github.com/tomasz-grzeskowiak/dk-power-watch/actions/workflows/update-data.yml)

## Results

Analysis period for the findings: the complete years 2019–2025, which are final data and will not change. Details in [`notebooks/01_explore.ipynb`](notebooks/01_explore.ipynb).

### 1. Danish power got much cleaner, fast

West Denmark (DK1) went from 199 g CO2/kWh in 2021 to 51 g/kWh in 2025, a drop of about three quarters. East Denmark (DK2) was already low and stays around 40 g/kWh. Every year winter is dirtier than summer.

![CO2 per kWh, monthly average](reports/figures/co2_monthly.png)

### 2. The time of day matters

From spring to autumn the greenest hours are around midday (12:00–14:00), when solar power peaks, and the dirtiest ones are in the evening (19:00–21:00). In winter the cleanest hours are at night. Prices follow the same daily shape.

![CO2 per kWh by hour of the day](reports/figures/co2_by_hour.png)

### 3. Wind makes power cheap and clean, and negative prices are now normal

In DK1 the median price in very windy hours is about a third of the price in calm hours, and CO2 drops by more than 80 %. Negative day-ahead prices went from under 200 hours a year before 2023 to 441 hours in DK1 in 2025 (5 % of the year). Cheap and green overlap, but only partly: about 30 % of the cheapest hours are also among the greenest, so picking good hours needs both numbers.

![Price and CO2 against wind share](reports/figures/wind_price_co2.png)

![Hours with negative prices](reports/figures/negative_prices.png)

## Model: tomorrow's CO2 per hour

Every evening, after Energinet publishes its day-ahead wind and solar forecast at 18:00, the model forecasts `CO2PerkWh` for each hour of the next day in DK1 and DK2. Details in [`notebooks/02_model.ipynb`](notebooks/02_model.ipynb).

- **Features:** Energinet's day-ahead wind and solar forecast, tomorrow's day-ahead price, the calendar, and measurements from **at least 48 hours earlier** (CO2, and how much coal, gas and other thermal plants ran). A test checks that changing anything measured after 18:00 the day before changes no feature.
- **Split by time, never at random:** validation 2025, test 2026. The training window was chosen on 2025: the **last two years** work best, because the power system changes so fast that older years mislead the model.
- **Model:** scikit-learn `HistGradientBoostingRegressor`, retrained on the last two years. The back-test retrains every week, using only data known the evening before; the daily job retrains every day.

Mean absolute error on the test period (1 January – 6 December 2026), g CO2/kWh:

| Method | DK1 | DK2 |
|---|---:|---:|
| Same hour two days earlier (naive) | 35.3 | 19.7 |
| Same hour one week earlier (naive) | 40.6 | 21.8 |
| Gradient boosting, trained once on 2024–2025 | 25.5 | 11.4 |
| **Gradient boosting, retrained weekly** | **15.5** | **10.8** |

The retrained model halves the error of the best naive forecast (−56 % in DK1, −45 % in DK2). What matters on the dashboard is picking the best hours: using power in the 3-hour block the model picks gives **90 % (DK1) and 80 % (DK2) of the possible CO2 saving** against a random time of day (the naive forecast: 57 % and 44 %). The dashboard computes the same measure for its live record. The most useful features are recent coal production, the onshore wind and solar forecasts, and the day-ahead price.

![Forecast vs. measured, one week](reports/figures/model_week.png)

Limitations: 2026 is still preliminary data. Energinet's own CO2 prognosis (`CO2EmisProg`) is not used as a baseline: it uses a different method (about 85 g/kWh on average in 2026, against 48 g/kWh here) and is revised during the day, so its history is not the forecast as published. The dashboard therefore keeps its own **live record**: every published forecast is stored in [`data/predictions.csv`](data/predictions.csv) and never changed, and compared with the measured values.

## How it works

```mermaid
flowchart LR
    A[Energi Data Service API] -->|every evening, GitHub Actions| B[data/raw<br/>monthly CSV files]
    B --> C[Notebooks<br/>analysis]
    B --> D[Model<br/>retrained daily]
    D --> E[data/predictions.csv<br/>published forecasts]
    D --> F[Dashboard<br/>GitHub Pages]
```

1. **Collect:** a GitHub Action runs every evening at 18:17 UTC, downloads the last 60 days and commits new or corrected data. Re-downloading recent days matters because Energinet replaces its first, live-based figures (`Initial`) with settlement data (`Preliminary`) only about a month later.
2. **Predict:** the same job retrains the model on the last two years and forecasts every hour of tomorrow (`python -m dkpower.predict`).
3. **Show:** the job publishes `site/` with the new forecast to GitHub Pages.

## Data

| Dataset | What | Resolution |
|---|---|---|
| `GenerationProdTypeExchange` | Production by type, exchange, consumption, CO2 per kWh | Hour |
| `Forecasts_Hour` | Energinet's wind and solar forecasts | Hour |
| `Elspotprices` | Day-ahead prices until 2025-09-30 | Hour |
| `DayAheadPrices` | Day-ahead prices from 2025-10-01 | 15 minutes |

Prices are wholesale day-ahead prices, without grid tariffs and taxes. Source: Energinet ([www.energidataservice.dk](https://www.energidataservice.dk)). The data is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m dkpower.update --since 2019-01-01   # first download, a few minutes
python -m dkpower.update                      # later: just the last 60 days
pytest                                        # offline tests
python -m dkpower.model                       # evaluate the model (a few minutes) -> reports/evaluation.json
python -m dkpower.predict                     # forecast tomorrow -> site/data/latest.json
python -m http.server --directory site        # dashboard on http://localhost:8000
jupyter lab                                   # open notebooks/
```

Python 3.14.

## Project structure

```
dkpower/          download, store and combine the data; features, model, daily forecast
  datasets.py     the datasets, their keys and columns
  api.py          API client with retries on HTTP 429
  store.py        monthly CSV files in data/raw
  prices.py       one hourly price series across the 2025 dataset change
  update.py       command line: python -m dkpower.update
  features.py     hourly table and model features (no data later than 18:00 the day before)
  model.py        time-based split, baselines, gradient boosting, evaluation
  predict.py      daily forecast, archive of published forecasts, dashboard data
data/raw/         the downloaded data, updated daily
data/predictions.csv   every published forecast
notebooks/        01 exploration and findings, 02 model
reports/          figures and evaluation.json
site/             the dashboard (static HTML, reads data/latest.json)
tests/            offline tests
.github/workflows daily update, forecast and deploy; tests
```

## Author

Tomasz Grześkowiak · [Portfolio](https://tomasz-grzeskowiak.github.io/) · [LinkedIn](https://www.linkedin.com/in/tomasz-grzeskowiak)
