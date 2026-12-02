"""Download new data and merge it into data/raw.

    python -m dkpower.update                     # last 14 days (what the daily job runs)
    python -m dkpower.update --since 2019-01-01  # first full download
    python -m dkpower.update --dataset Forecasts_Hour --days 3

Data is requested month by month in Danish local dates, the way the API expects.
"""

from __future__ import annotations

import argparse
from datetime import date, timedelta
from typing import Callable, Iterable, Iterator

import requests

from .api import fetch_records
from .datasets import ALL, BY_NAME, Dataset
from .store import DATA_DIR, records_to_frame, save


def month_windows(start: date, end: date) -> Iterator[tuple[date, date]]:
    """Split [start, end) into windows that never cross a month boundary."""
    current = start
    while current < end:
        next_month = (current.replace(day=1) + timedelta(days=32)).replace(day=1)
        stop = min(next_month, end)
        yield current, stop
        current = stop


def update(
    datasets: Iterable[Dataset],
    since: date,
    until: date,
    *,
    session: requests.Session | None = None,
    fetch: Callable = fetch_records,
    data_dir=DATA_DIR,
    log: Callable[[str], None] = print,
) -> dict[str, int]:
    """Fetch every dataset between since and until; return rows downloaded per dataset."""
    http = session or requests.Session()
    counts: dict[str, int] = {}
    for ds in datasets:
        start = max(since, ds.first) if ds.first else since
        stop = min(until, ds.last) if ds.last else until
        counts[ds.name] = 0
        if start >= stop:
            log(f"{ds.name}: nothing to fetch for {since}..{until}")
            continue
        for a, b in month_windows(start, stop):
            records = fetch(ds.name, a.isoformat(), b.isoformat(),
                            columns=ds.columns, filter=ds.filter, session=http)
            save(records_to_frame(records, ds), ds, data_dir=data_dir)
            counts[ds.name] += len(records)
            log(f"{ds.name}: {a}..{b} -> {len(records)} rows")
    return counts


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Update raw data from Energi Data Service.")
    parser.add_argument("--since", type=date.fromisoformat, help="first Danish date to fetch (YYYY-MM-DD)")
    parser.add_argument("--days", type=int, default=14, help="fetch the last N days (default 14)")
    parser.add_argument("--until", type=date.fromisoformat,
                        help="stop before this date (default: the day after tomorrow, to include day-ahead data)")
    parser.add_argument("--dataset", action="append", choices=sorted(BY_NAME),
                        help="only this dataset (can be repeated)")
    args = parser.parse_args(argv)

    today = date.today()
    since = args.since or today - timedelta(days=args.days)
    until = args.until or today + timedelta(days=2)
    datasets = [BY_NAME[n] for n in args.dataset] if args.dataset else list(ALL)

    counts = update(datasets, since, until)
    total = sum(counts.values())
    print(f"Done: {total} rows from {since} to {until}: " +
          ", ".join(f"{k}={v}" for k, v in counts.items()))


if __name__ == "__main__":
    main()
