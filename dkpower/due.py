"""Is there a forecast to publish right now?

    python -m dkpower.due        # prints due=true or due=false

GitHub often starts scheduled workflows hours late. The workflow therefore asks to be started
many times a day, and this check decides whether a start has any work to do. Standard library
only, so it runs before anything is installed.
"""

from __future__ import annotations

import csv
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Copenhagen")
FORECAST_HOUR = 18    # Energinet publishes tomorrow's wind and solar forecast at 18:00 Danish time
PREDICTIONS = Path(__file__).resolve().parent.parent / "data" / "predictions.csv"


def forecast_days(path: Path = PREDICTIONS) -> set[date]:
    """The Danish days that already have a published forecast."""
    if not path.exists():
        return set()
    with path.open(newline="", encoding="utf-8") as f:
        return {datetime.fromisoformat(row["time_utc"]).astimezone(TZ).date() for row in csv.DictReader(f)}


def due(now: datetime, done: set[date]) -> bool:
    """From 18:00 Danish time tomorrow's forecast is due; before that, only a missing one for today."""
    local = now.astimezone(TZ)
    day = local.date() + timedelta(days=1 if local.hour >= FORECAST_HOUR else 0)
    return day not in done


if __name__ == "__main__":
    print(f"due={'true' if due(datetime.now(timezone.utc), forecast_days()) else 'false'}")
