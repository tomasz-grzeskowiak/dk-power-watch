"""A small, polite client for the Energi Data Service API.

    GET https://api.energidataservice.dk/dataset/{name}?start=...&end=...&filter=...&limit=0

- start/end are Danish local dates; end is exclusive.
- limit=0 returns all records in the window.
- The answer is JSON: {"total": ..., "dataset": ..., "records": [ {...}, ... ]}.
- Too many requests -> HTTP 429. We wait and try again instead of hammering the service.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any, Callable

import requests

BASE_URL = "https://api.energidataservice.dk/dataset/"


class ApiError(RuntimeError):
    """The API did not return data after all attempts."""


def _retry_after(resp: requests.Response) -> float | None:
    """Seconds the server asks us to wait, from the header or the message text."""
    header = resp.headers.get("Retry-After")
    if header and header.strip().isdigit():
        return float(header)
    match = re.search(r"(\d+)\s*second", resp.text or "")
    return float(match.group(1)) if match else None


def fetch_records(
    dataset: str,
    start: str,
    end: str,
    *,
    columns: tuple[str, ...] | None = None,
    filter: dict | None = None,
    session: requests.Session | None = None,
    max_attempts: int = 5,
    pause: float = 0.5,
    timeout: float = 180,
    sleep: Callable[[float], None] = time.sleep,
    log: Callable[[str], None] = lambda msg: print(msg, flush=True),
) -> list[dict[str, Any]]:
    """Download all records of `dataset` between start (incl.) and end (excl.)."""
    params: dict[str, Any] = {"start": start, "end": end, "limit": 0}
    if columns:
        params["columns"] = ",".join(columns)
    if filter:
        params["filter"] = json.dumps(filter, separators=(",", ":"))

    http = session or requests.Session()
    for attempt in range(1, max_attempts + 1):
        try:
            resp = http.get(BASE_URL + dataset, params=params, timeout=timeout)
        except requests.RequestException as exc:
            if attempt == max_attempts:
                raise ApiError(f"{dataset} {start}..{end}: {exc}") from exc
            log(f"  {dataset}: {type(exc).__name__}, retrying in {2 ** attempt}s")
            sleep(2 ** attempt)
            continue

        if resp.status_code == 200:
            sleep(pause)  # be nice to a free service
            return resp.json().get("records", [])

        if resp.status_code == 429 or resp.status_code >= 500:
            if attempt == max_attempts:
                break
            wait = _retry_after(resp) or 2 ** attempt
            log(f"  {dataset}: HTTP {resp.status_code}, waiting {wait:.0f}s (attempt {attempt}/{max_attempts})")
            sleep(wait)
            continue

        raise ApiError(f"{dataset} {start}..{end}: HTTP {resp.status_code}: {resp.text[:300]}")

    raise ApiError(f"{dataset} {start}..{end}: no data after {max_attempts} attempts")
