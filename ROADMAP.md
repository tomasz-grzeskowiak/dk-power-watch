# Roadmap

Four weekends, each ending with something that works and is on GitHub.
Tick the boxes as you go; small finished steps beat a big unfinished plan.

## Weekend 1 · Data

- [x] Create the repository and push the skeleton.
- [x] Run the tests: `pytest`.
- [x] First download: `python -m dkpower.update --since 2019-01-01`, then commit `data/raw`.
      (Or run the "Update data" workflow on GitHub with `since = 2019-01-01`.)
- [x] Check that the daily "Update data" workflow runs and commits.
- [x] Notebook `01_explore.ipynb`: sanity checks and first look (missing hours, summer time, versions, units).
- [x] Write the first three findings.

## Weekend 2 · Analysis

- [x] Analysis in sections 2–4 of `01_explore.ipynb` (instead of a separate `02_analysis.ipynb`).
- [x] Greenest hours of the day per season, for DK1 and DK2.
- [x] Wind share vs. CO2 intensity vs. price. How often are prices negative, and is it growing?
- [x] Do the cheapest and the greenest hours overlap?
- [ ] Export when it is windy: where does the power go? (later)
- [x] Save 2–3 charts to `reports/figures/` and put the findings in the README under "Results".

## Weekend 3 · Model

Predict tomorrow's hourly `CO2PerkWh` per price area, as if it were 18:00 today.

- [x] Features: Energinet's `ForecastDayAhead` for wind and solar, hour, weekday, month.
- [x] Watch for leakage: at 18:00 you don't know today's evening yet. Use values from **two days** before the target hour, not one.
- [x] Baselines first: (a) same hour two days earlier, (b) same hour one week earlier.
- [x] Time-based split: validate on 2025, test on 2026. No random split. (Trained on the last two years only: chosen on 2025.)
- [x] Model: start with `HistGradientBoostingRegressor` from scikit-learn.
- [x] Compare MAE with the baselines; which features matter (permutation importance)?
- [x] Notebook `02_model.ipynb` + a short "Model" section in the README.

## Weekend 4 · Automation and dashboard

- [x] `dkpower/predict.py`: load the latest data, predict tomorrow, write `site/data/latest.json`.
- [x] Add a prediction step to the daily workflow.
- [x] `site/index.html`: today and tomorrow per hour, greenest hours highlighted, last update time.
- [x] Publish with GitHub Pages from the workflow (same as the portfolio).
- [x] Final README: link to the dashboard, results.
- [x] Dashboard screenshots in the README (after the first deploy).
- [x] Add the project to the portfolio.
- [ ] Write a LinkedIn post.

## Before an interview

Be ready to explain, in your own words:

- why the data is stored as monthly CSV files and why the last 60 days are downloaded again;
- how the 2025 change from hourly to 15-minute prices is handled;
- what data leakage is and how the model avoids it;
- why a time-based split and why the baselines;
- what you would do next with more time.

## Ideas for later

- Archive Energinet's CO2 prognosis as published each evening, for a fair comparison with our forecast.
- Neighbouring countries' prices and weather (temperature drives combined heat and power) as features.

- Re-download the previous year in June, when Energinet publishes final figures.
- Add weather data from DMI's open data.
- Compare the model with Energinet's own CO2 prognosis.
