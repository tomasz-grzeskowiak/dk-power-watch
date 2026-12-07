# Danish Power Watch

**When is electricity in Denmark cleanest and cheapest tomorrow?** Every evening this project forecasts the CO2 emissions of each hour of the next day, puts them next to the known electricity price and publishes the best hours on a small website. It is built on open data from Energinet, the Danish transmission system operator, and runs by itself on GitHub.

**Live dashboard: [tomasz-grzeskowiak.github.io/dk-power-watch](https://tomasz-grzeskowiak.github.io/dk-power-watch/)**, updated every evening.

[![Tests](https://github.com/tomasz-grzeskowiak/dk-power-watch/actions/workflows/tests.yml/badge.svg)](https://github.com/tomasz-grzeskowiak/dk-power-watch/actions/workflows/tests.yml)
[![Update data](https://github.com/tomasz-grzeskowiak/dk-power-watch/actions/workflows/update-data.yml/badge.svg)](https://github.com/tomasz-grzeskowiak/dk-power-watch/actions/workflows/update-data.yml)

Sister project: [DK Offshore Watch](https://github.com/tomasz-grzeskowiak/dk-offshore-watch) ([website](https://tomasz-grzeskowiak.github.io/dk-offshore-watch/)), on how the weather affects work at Danish offshore wind farms.

![The dashboard: tomorrow's best hours, then CO2 and price hour by hour](docs/screenshots/dashboard.png)

## Why

In 2025 Danish wind turbines and solar panels produced as much electricity as 59 % of what Denmark used. Because the wind changes from hour to hour, so do the price and the CO2 of the power: on a typical day in West Denmark in 2025 the dirtiest hour emitted about five times as much CO2 per kWh as the cleanest one, and the most expensive hour cost about three times as much as the cheapest. On one day in four the price even dropped to zero or below.

A lot of electricity use can wait a few hours: charging an electric car, a heat pump heating the water tank, a dishwasher or a washing machine. Moving it to the right hours saves money and CO2 at the same time. But only half of what you need to know is public in advance:

- **The price** of every hour of tomorrow is known from the early afternoon, when the day-ahead auction closes.
- **How clean** each hour will be is not. Energinet publishes its own CO2 prognosis, but it uses a different method and is revised during the day, so its stored history is not the forecast as it was first published and cannot be checked fairly (see [Limitations](#limitations)).

So this project does three things:

1. **Explains** with seven years of data how Danish power changed and why price and CO2 move together (the [results](#results-what-the-data-shows)).
2. **Forecasts** tomorrow's CO2 per kWh for every hour, at 18:00 the evening before, with a machine-learning model that is tested honestly on a year it has never seen.
3. **Publishes** the answer every evening as one clear sentence, "the best time to use electricity tomorrow is 21:00–24:00", and keeps a public record of how good each forecast turned out to be.

## What the dashboard shows

**The answer at the top.** For the selected day: the best 3 hours in a row, how much cleaner and cheaper they are than the day's average, and the worst time. For past days it shows the best time as measured, and whether our forecast from the evening before picked it.

**Hour by hour.** A strip with one square per hour, from green (best hour of the day) to red (worst), for CO2, price and both together. Below it, CO2 and price get their own cards with a bar chart. A day switcher (yesterday, today, tomorrow, and back through the last 30 days) controls the whole page.

**The last 30 days** as a heat map: every row a day, every square an hour. Windy days show up as green rows. Clicking a day opens it above.

![The last 30 days: CO2 per hour in West Denmark](docs/screenshots/history.png)

**How good is the forecast?** The test results in plain words, and a live record that compares every published forecast with what was measured afterwards. **Where the data comes from** links every dataset and explains the words used on the page.

The page works on a phone and has a dark mode.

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

One day in the life of the project (Danish time):

| When | What happens |
|---|---|
| Early afternoon | The day-ahead auction sets tomorrow's price for every hour. |
| 18:00 | Energinet publishes its wind and solar forecast for tomorrow, the most important input of the model. |
| 19:17 (20:17 in summer) | A GitHub Action downloads the last 60 days of data, retrains the model on the last two years, forecasts every hour of tomorrow, stores the forecast for good in `data/predictions.csv`, and publishes the dashboard to GitHub Pages. |
| The days after | Measured values come in. The dashboard compares them with the forecast as it was published. |

Details:

1. **Collect** (`python -m dkpower.update`): downloads the last 60 days and commits new or corrected data. Re-downloading recent days matters because Energinet replaces its first, live-based figures (`Initial`) with settlement data (`Preliminary`) only about a month later.
2. **Predict** (`python -m dkpower.predict`): retrains the model on the last two years and forecasts every hour of tomorrow. A forecast that has been published is never changed.
3. **Show**: `site/index.html` is one static HTML file with plain JavaScript and SVG charts, no framework and no server. It reads `site/data/latest.json`: tomorrow, the last 30 days hour by hour, the test results and the live record.

The whole thing costs nothing to run: the data is open, and GitHub Actions and GitHub Pages are free for public repositories.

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
- Energinet's own CO2 prognosis (`CO2EmisProg`) is not used as a baseline: it uses a different method (about 85 g/kWh on average in 2026, against 48 g/kWh here) and is revised during the day, so its history is not the forecast as published. The dashboard therefore keeps its own **live record**: every published forecast is stored in [`data/predictions.csv`](data/predictions.csv), never changed, and compared with the measured values.
- Retraining every week was added after looking at the test year once (the first model drifted as the power system got cleaner). It was then checked on the validation year too, where it also helps. Notebook 02 says this openly.

## Design choices

- **No look into the future.** The forecast for a day only uses what is known at 18:00 the day before. Lags are at least 48 hours, and a test proves that changing later data changes no feature.
- **Honest evaluation.** A split by time, a test year that was not used for any choice, simple baselines to beat, and a public record of every forecast as it was published.
- **A measure that fits the use.** Besides the usual error per hour, the model is judged on what the dashboard does with it: picking the best hours.
- **Fixed findings.** The analysis uses complete, final years (2019–2025), so its numbers do not move when new data comes in.
- **Small and free to run.** Python with pandas and scikit-learn, CSV files in the repository, one static HTML page, GitHub Actions and GitHub Pages.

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
docs/screenshots/ the pictures in this README
notebooks/        01 exploration and findings, 02 model
reports/          figures and evaluation.json
site/             the dashboard (static HTML, reads data/latest.json)
tests/            offline tests
.github/workflows daily update, forecast and deploy; tests
```

## Author

Tomasz Grześkowiak · [Portfolio](https://tomasz-grzeskowiak.github.io/) ([this project in my portfolio](https://tomasz-grzeskowiak.github.io/#/project/dk-power-watch)) · [LinkedIn](https://www.linkedin.com/in/tomasz-grzeskowiak)
