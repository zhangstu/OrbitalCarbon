#!/usr/bin/env python3
"""Download Electricity Maps carbon-intensity data for solar manufacturing.

The script uses the Electricity Maps v4 past-range endpoint and writes one CSV
per country plus a combined CSV. Historical hourly requests are split into
10-day windows, matching the API limit documented for hourly granularity.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Tuple


DEFAULT_API_BASE = "https://api.electricitymap.org"
DEFAULT_ENDPOINT = "/v4/carbon-intensity/past-range"
DEFAULT_ZONES: Dict[str, str] = {
    "China": "CN",
    "India": "IN",
    "United States": "US",
    "Vietnam": "VN",
}
CSV_FIELDS = [
    "country",
    "zone",
    "datetime",
    "carbonIntensity",
    "isEstimated",
    "estimationMethod",
    "emissionFactorType",
    "updatedAt",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download 2024 Electricity Maps carbon-intensity CSVs."
    )
    parser.add_argument(
        "--token",
        default=os.environ.get("ELECTRICITYMAPS_TOKEN")
        or os.environ.get("ELECTRICITY_MAPS_TOKEN"),
        help="Electricity Maps API token. Defaults to ELECTRICITYMAPS_TOKEN.",
    )
    parser.add_argument("--api-base", default=DEFAULT_API_BASE)
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    parser.add_argument("--out-dir", default="data/electricitymaps")
    parser.add_argument("--start", default="2024-01-01T00:00:00Z")
    parser.add_argument("--end", default="2025-01-01T00:00:00Z")
    parser.add_argument("--chunk-days", type=int, default=10)
    parser.add_argument("--sleep", type=float, default=0.2)
    parser.add_argument(
        "--temporal-granularity",
        default="hourly",
        choices=["5_minutes", "15_minutes", "hourly", "daily", "monthly"],
    )
    parser.add_argument(
        "--emission-factor-type",
        default="lifecycle",
        choices=["lifecycle", "direct"],
    )
    parser.add_argument(
        "--flow-traced",
        default="true",
        choices=["true", "false"],
        help="Whether to use flow-traced consumption mix. Electricity Maps defaults to true.",
    )
    parser.add_argument(
        "--disable-estimations",
        action="store_true",
        help="Request measured-only data where available.",
    )
    parser.add_argument(
        "--zone",
        action="append",
        default=[],
        metavar="COUNTRY=ZONE",
        help="Override or add a country-zone mapping, e.g. 'United States=US-CAL-CISO'.",
    )
    return parser.parse_args()


def parse_iso_utc(value: str) -> datetime:
    normalized = value.replace("Z", "+00:00")
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def format_iso_utc(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00", "Z"
    )


def iter_windows(start: datetime, end: datetime, days: int) -> Iterable[Tuple[datetime, datetime]]:
    current = start
    delta = timedelta(days=days)
    while current < end:
        next_end = min(current + delta, end)
        yield current, next_end
        current = next_end


def parse_zone_overrides(overrides: List[str]) -> Dict[str, str]:
    zones = dict(DEFAULT_ZONES)
    for item in overrides:
        if "=" not in item:
            raise SystemExit(f"Invalid --zone value {item!r}; expected COUNTRY=ZONE")
        country, zone = item.split("=", 1)
        country = country.strip()
        zone = zone.strip()
        if not country or not zone:
            raise SystemExit(f"Invalid --zone value {item!r}; expected COUNTRY=ZONE")
        zones[country] = zone
    return zones


def request_json(
    api_base: str,
    endpoint: str,
    token: str,
    params: Dict[str, str],
) -> Dict:
    url = api_base.rstrip("/") + endpoint + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"auth-token": token})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} for {url}: {body}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Request failed for {url}: {exc}") from exc


def extract_rows(payload: Dict, country: str, zone: str) -> List[Dict[str, str]]:
    series = None
    for key in ("history", "data"):
        if isinstance(payload.get(key), list):
            series = payload[key]
            break
    if series is None and "carbonIntensity" in payload:
        series = [payload]
    if series is None:
        raise RuntimeError(f"Could not find a time-series list in response for {country}/{zone}.")

    rows: List[Dict[str, str]] = []
    for item in series:
        carbon_intensity = item.get("carbonIntensity")
        timestamp = item.get("datetime")
        if carbon_intensity is None or timestamp is None:
            continue
        rows.append(
            {
                "country": country,
                "zone": item.get("zone") or payload.get("zone") or zone,
                "datetime": timestamp,
                "carbonIntensity": carbon_intensity,
                "isEstimated": item.get("isEstimated", ""),
                "estimationMethod": item.get("estimationMethod", ""),
                "emissionFactorType": item.get("emissionFactorType", ""),
                "updatedAt": item.get("updatedAt", payload.get("updatedAt", "")),
            }
        )
    return rows


def dedupe_sort(rows: List[Dict[str, str]]) -> List[Dict[str, str]]:
    by_key = {(row["country"], row["zone"], row["datetime"]): row for row in rows}
    return sorted(by_key.values(), key=lambda row: (row["country"], row["zone"], row["datetime"]))


def write_csv(path: Path, rows: List[Dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    args = parse_args()
    if not args.token:
        print(
            "Missing API token. Set ELECTRICITYMAPS_TOKEN or pass --token.",
            file=sys.stderr,
        )
        return 2

    start = parse_iso_utc(args.start)
    end = parse_iso_utc(args.end)
    if start >= end:
        raise SystemExit("--start must be before --end")

    zones = parse_zone_overrides(args.zone)
    out_dir = Path(args.out_dir)
    all_rows: List[Dict[str, str]] = []

    for country, zone in zones.items():
        country_rows: List[Dict[str, str]] = []
        for window_start, window_end in iter_windows(start, end, args.chunk_days):
            params = {
                "zone": zone,
                "start": format_iso_utc(window_start),
                "end": format_iso_utc(window_end),
                "temporalGranularity": args.temporal_granularity,
                "emissionFactorType": args.emission_factor_type,
                "flowTraced": args.flow_traced,
            }
            if args.disable_estimations:
                params["disableEstimations"] = "true"

            print(
                f"Downloading {country} ({zone}) "
                f"{params['start']} to {params['end']}",
                file=sys.stderr,
            )
            payload = request_json(args.api_base, args.endpoint, args.token, params)
            country_rows.extend(extract_rows(payload, country, zone))
            time.sleep(args.sleep)

        country_rows = dedupe_sort(country_rows)
        write_csv(out_dir / f"electricitymaps_ci_2024_{zone}.csv", country_rows)
        print(f"Wrote {len(country_rows)} rows for {country} ({zone}).", file=sys.stderr)
        all_rows.extend(country_rows)

    all_rows = dedupe_sort(all_rows)
    write_csv(out_dir / "electricitymaps_ci_2024_combined.csv", all_rows)
    print(f"Wrote combined CSV with {len(all_rows)} rows.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
