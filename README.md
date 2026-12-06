# Danish Power Watch

When is Danish electricity greenest and cheapest, and can we predict it a day ahead?

A data project on open data from Energinet, the Danish transmission system operator: wind and solar production, consumption, exchange with neighbouring countries, CO2 per kWh and day-ahead prices for the two Danish price areas, DK1 (west) and DK2 (east).

> **Status:** work in progress. See [ROADMAP.md](ROADMAP.md).

## How it works

```mermaid
flowchart LR
    A[Energi Data Service API] -->|daily GitHub Action| B[data/raw<br/>monthly CSV files]
    B --> C[Notebooks<br/>analysis]
    B --> D[Model<br/>next-day forecast]
    D --> E[Dashboard<br/>GitHub Pages]
```

1. **Collect:** a GitHub Action runs every morning, downloads the last 60 days and commits new or corrected data. Re-downloading recent days matters because Energinet replaces its first, live-based figures (`Initial`) with settlement data (`Preliminary`) only about a month later.
2. **Analyse:** notebooks explore when power is green and cheap, and how that depends on wind.
3. **Predict:** a model forecasts tomorrow's CO2 intensity per hour from Energinet's day-ahead wind and solar forecasts.
4. **Show:** a small dashboard with today's and tomorrow's greenest hours, updated automatically.

## Questions

- At what times of day and year is Danish electricity greenest?
- How much does wind explain CO2 intensity and price? How often are prices negative?
- How different are DK1 and DK2?
- Can a simple model beat naive forecasts of tomorrow's CO2 intensity?

## Results

_Coming soon: findings from the notebooks and the model._

## Data

| Dataset | What | Resolution |
|---|---|---|
| `GenerationProdTypeExchange` | Production by type, exchange, consumption, CO2 per kWh | Hour |
| `Forecasts_Hour` | Energinet's wind and solar forecasts | Hour |
| `Elspotprices` | Day-ahead prices until 2025-09-30 | Hour |
| `DayAheadPrices` | Day-ahead prices from 2025-10-01 | 15 minutes |

Source: Energinet ([www.energidataservice.dk](https://www.energidataservice.dk)). The data is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m dkpower.update --since 2019-01-01   # first download, a few minutes
python -m dkpower.update                      # later: just the last 60 days
pytest                                        # offline tests
jupyter lab                                   # open notebooks/
```

## Project structure

```
dkpower/          download, store and combine the data
  datasets.py     the datasets, their keys and columns
  api.py          API client with retries on HTTP 429
  store.py        monthly CSV files in data/raw
  prices.py       one hourly price series across the 2025 dataset change
  update.py       command line: python -m dkpower.update
data/raw/         the downloaded data, updated daily
notebooks/        analysis
tests/            offline tests
.github/workflows daily data update and tests
```

## Author

Tomasz Grześkowiak · [Portfolio](https://tomasz-grzeskowiak.github.io/) · [LinkedIn](https://www.linkedin.com/in/tomasz-grzeskowiak)
