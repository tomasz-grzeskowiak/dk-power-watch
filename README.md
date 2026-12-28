# Danish Power Watch

**When is electricity in Denmark cleanest and cheapest tomorrow?** Every evening this project forecasts the CO2 per kWh of each hour of the next day, puts it next to the known electricity price and publishes the best hours. Open data from Energinet, the Danish transmission system operator; runs by itself on GitHub.

**Live dashboard: [tomasz-grzeskowiak.github.io/dk-power-watch](https://tomasz-grzeskowiak.github.io/dk-power-watch/)**

| | West Denmark (DK1) | East Denmark (DK2) |
|---|---:|---:|
| **Share of the possible CO2 saving** you get by following the forecast's best 3 hours, test year 2026 | **90 %** | **80 %** |
| Forecast error per hour, test year 2026 (in brackets: simply assuming the same as two days earlier) | 15.5 g/kWh (35.3) | 10.8 g/kWh (19.7) |
| The same, live: the first 13 published forecasts, 6–18 December 2026 | 16.4 g/kWh (39.1) | 7.9 g/kWh (15.1) |

[![Tests](https://github.com/tomasz-grzeskowiak/dk-power-watch/actions/workflows/tests.yml/badge.svg)](https://github.com/tomasz-grzeskowiak/dk-power-watch/actions/workflows/tests.yml)
[![Update data](https://github.com/tomasz-grzeskowiak/dk-power-watch/actions/workflows/update-data.yml/badge.svg)](https://github.com/tomasz-grzeskowiak/dk-power-watch/actions/workflows/update-data.yml)

![The dashboard: tomorrow's best hours, then CO2 and price hour by hour](docs/screenshots/dashboard.png)

## Why

The wind changes from hour to hour, and with it the price and the CO2 of Danish power. On a typical day in West Denmark in 2025 the dirtiest hour emitted about five times as much CO2 per kWh as the cleanest one, and the most expensive hour cost about three times as much as the cheapest.

Charging an electric car or running a dishwasher can wait a few hours. To pick the right ones you need two numbers. **The price** of every hour of tomorrow is known from the early afternoon. **How clean** each hour will be has to be forecast, and Energinet's own prognosis is revised during the day, so nobody can check afterwards how good it was when it was first published. This project makes its own forecast, stores it as published and shows how good it turned out to be.

## What the dashboard shows

- **The answer:** the best 3 hours in a row for the selected day, how much cleaner and cheaper they are than the average, and the worst time.
- **Hour by hour:** CO2 and price from green (best hour of the day) to red (worst), for tomorrow and any of the last 30 days. On past days the measured values stand next to our forecast.
- **The last 30 days** as a heat map. Windy days show up as green rows.
- **How good is the forecast?** The test results in plain words and the live record.

![The last 30 days: CO2 per hour in West Denmark](docs/screenshots/history.png)

<p>
  <img src="docs/screenshots/phone.png" alt="The dashboard on a phone" width="260">
  &nbsp;
  <img src="docs/screenshots/dark.png" alt="Hour by hour in dark mode" width="560">
</p>

## How it works

```mermaid
flowchart LR
    A[Energi Data Service API] -->|every evening, GitHub Actions| B[data/raw<br/>monthly CSV files]
    B --> C[Notebooks<br/>analysis]
    B --> D[Model<br/>retrained daily]
    D --> E[data/predictions.csv<br/>published forecasts]
    D --> F[Dashboard<br/>GitHub Pages]
```

1. **Early afternoon:** the day-ahead auction sets tomorrow's price for every hour.
2. **18:00 Danish time:** Energinet publishes its wind and solar forecast for tomorrow, the most important input of the model.
3. **In the evening** a GitHub Action downloads the last 60 days of data (Energinet corrects its first figures about a month later), retrains the model on the last two years, forecasts every hour of tomorrow and publishes the dashboard, one static HTML page without a framework or a server.
4. **The days after:** measured values come in and are compared with the stored forecast, which is never changed.

GitHub can start scheduled jobs hours late: 11 of the first 14 forecasts went online after their day had begun. Since 19 December 2026 the workflow asks for a start every half hour and publishes at the first one after 18:00. Every forecast, late or not, uses only data from before 18:00 the evening before, and [`data/predictions.csv`](data/predictions.csv) records when each one really went online (`published_utc`).

## Results: what the data shows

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

The retrained model halves the error of the best naive forecast (−56 % in DK1, −45 % in DK2). The most useful features are recent coal production, the onshore wind and solar forecasts, and the day-ahead price.

**What matters on the dashboard is picking the best hours**, not hitting every value to the gram. Using power in the 3-hour block the model picks gives **90 % (DK1) and 80 % (DK2) of the possible CO2 saving** compared with a random time of day; the naive forecast gets 57 % and 44 %. On 62 % (DK1) and 50 % (DK2) of days the model's block is the truly best one, and on most other days it is almost as clean. The dashboard computes the same measure for its live record. More measures (R², rank correlation within a day, regret) in notebook 02.

![Forecast vs. measured, one week](reports/figures/model_week.png)

### Limitations

- 2026 is still preliminary data and can change slightly when Energinet publishes final figures.
- Energinet's own CO2 prognosis (`CO2EmisProg`) is not used as a baseline: it uses a different method (about 85 g/kWh on average in 2026, against 48 g/kWh here) and is revised during the day, so its stored history is not the forecast as first published.
- Retraining every week was added after looking at the test year once (the first model drifted as the power system got cleaner). It was then checked on the validation year too, where it also helps. Notebook 02 says this openly.

## Design choices

- **No look into the future.** A forecast uses only what is known at 18:00 the day before, and a test proves that changing later data changes no feature.
- **Honest evaluation.** A split by time, simple baselines to beat, the one decision made after seeing the test year written down above, and a public record of every forecast.
- **A measure that fits the use.** Besides the error per hour, the model is judged on picking the best hours.
- **Fixed findings.** The analysis uses complete, final years (2019–2025), so its numbers do not move when new data comes in.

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
  due.py          is there a forecast to publish now? (runs first in the daily job)
data/raw/         the downloaded data, updated daily
data/predictions.csv   every published forecast
docs/screenshots/ the pictures in this README
notebooks/        01 exploration and findings, 02 model
reports/          figures and evaluation.json
site/             the dashboard (static HTML, reads data/latest.json)
tests/            offline tests
.github/workflows daily update, forecast and deploy; tests
```

## Credits

**Author: Tomasz Grześkowiak** · [Portfolio](https://tomasz-grzeskowiak.github.io/) ([this project in my portfolio](https://tomasz-grzeskowiak.github.io/#/project/dk-power-watch)) · [LinkedIn](https://www.linkedin.com/in/tomasz-grzeskowiak)<br>Concept, analysis, design and code, with AI support in coding.

Sister project: [DK Offshore Watch](https://github.com/tomasz-grzeskowiak/dk-offshore-watch) ([website](https://tomasz-grzeskowiak.github.io/dk-offshore-watch/)), on how the weather affects work at Danish offshore wind farms.
