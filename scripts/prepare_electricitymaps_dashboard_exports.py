#!/usr/bin/env python3
"""Standardize Electricity Maps dashboard exports for the solar CI KDE.

The dashboard exports use verbose column names. This script converts them into
the compact schema used by plot_solar_manufacturing_ci_kde.py and adds an
"Other" location whose CI is a scalar global-average proxy.
"""

from __future__ import annotations

import argparse
import csv
import math
import re
import statistics
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Tuple


ZONE_TO_COUNTRY = {
    "CN": "China",
    "IN": "India",
    "US": "United States",
    "VN": "Vietnam",
}
TABLE2_SOLAR_PRODUCTION_SHARE = {
    "China": 86.4,
    "India": 3.3,
    "United States": 3.2,
    "Vietnam": 2.7,
    "Other": 4.4,
}
STANDARD_FIELDS = [
    "country",
    "zone",
    "datetime",
    "carbonIntensity",
    "carbonIntensityDirect",
    "carbonIntensityLifeCycle",
    "isEstimated",
    "estimationMethod",
    "dataSource",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Prepare Electricity Maps dashboard-export CSV files."
    )
    parser.add_argument(
        "--input-dir",
        required=True,
        help="Directory containing snapshots_*_{CN,IN,US,VN}-YYYY-hourly.csv.",
    )
    parser.add_argument("--out-dir", default="data/electricitymaps")
    parser.add_argument("--year", type=int, default=None)
    parser.add_argument(
        "--other-ci",
        type=float,
        default=None,
        help="Scalar CI for Other. If omitted, uses the mean of available region-hour life-cycle CI.",
    )
    parser.add_argument(
        "--ci-type",
        choices=["life_cycle", "direct"],
        default="life_cycle",
        help="Which CI column should populate the canonical carbonIntensity field.",
    )
    return parser.parse_args()


def find_column(fieldnames: Sequence[str], required_terms: Sequence[str]) -> str:
    for fieldname in fieldnames:
        lowered = fieldname.lower()
        if all(term in lowered for term in required_terms):
            return fieldname
    raise KeyError(" + ".join(required_terms))


def find_exactish_column(fieldnames: Sequence[str], candidates: Sequence[str]) -> str:
    lookup = {fieldname.lower(): fieldname for fieldname in fieldnames}
    for candidate in candidates:
        found = lookup.get(candidate.lower())
        if found:
            return found
    raise KeyError(", ".join(candidates))


def infer_zone(path: Path) -> str:
    match = re.search(r"_([A-Z]{2})-\d{4}-hourly\.csv$", path.name)
    if not match:
        raise ValueError(f"Could not infer zone from filename: {path.name}")
    return match.group(1)


def infer_year_from_rows(rows: Sequence[Dict[str, str]]) -> int:
    if not rows:
        raise ValueError("Cannot infer year from an empty row set.")
    return int(rows[0]["datetime"][:4])


def source_files(input_dir: Path) -> List[Path]:
    files = []
    for path in sorted(input_dir.glob("*.csv")):
        try:
            zone = infer_zone(path)
        except ValueError:
            continue
        if zone in ZONE_TO_COUNTRY:
            files.append(path)
    return files


def read_export(path: Path, ci_type: str) -> Tuple[str, List[Dict[str, str]]]:
    zone = infer_zone(path)
    expected_country = ZONE_TO_COUNTRY[zone]
    rows: List[Dict[str, str]] = []
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"Missing CSV header: {path}")
        fields = reader.fieldnames
        datetime_col = find_exactish_column(fields, ("Datetime (UTC)", "datetime", "Datetime"))
        country_col = find_exactish_column(fields, ("Country", "country"))
        zone_col = find_exactish_column(fields, ("Zone id", "zone", "zone id"))
        direct_col = find_column(fields, ("carbon intensity", "direct"))
        life_cycle_col = find_column(fields, ("carbon intensity", "life cycle"))
        source_col = find_exactish_column(fields, ("Data source", "dataSource"))
        estimated_col = find_exactish_column(fields, ("Data estimated", "isEstimated"))
        method_col = find_exactish_column(fields, ("Data estimation method", "estimationMethod"))

        for raw in reader:
            direct = parse_float(raw.get(direct_col, ""))
            life_cycle = parse_float(raw.get(life_cycle_col, ""))
            selected = life_cycle if ci_type == "life_cycle" else direct
            if selected is None:
                continue
            country = raw.get(country_col, "").strip() or expected_country
            if country == "USA":
                country = "United States"
            rows.append(
                {
                    "country": country,
                    "zone": raw.get(zone_col, "").strip() or zone,
                    "datetime": raw.get(datetime_col, "").strip(),
                    "carbonIntensity": f"{selected:.6f}",
                    "carbonIntensityDirect": "" if direct is None else f"{direct:.6f}",
                    "carbonIntensityLifeCycle": ""
                    if life_cycle is None
                    else f"{life_cycle:.6f}",
                    "isEstimated": raw.get(estimated_col, "").strip(),
                    "estimationMethod": raw.get(method_col, "").strip(),
                    "dataSource": raw.get(source_col, "").strip(),
                }
            )
    return zone, sorted(rows, key=lambda row: row["datetime"])


def parse_float(value: str) -> float | None:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(parsed):
        return None
    return parsed


def write_csv(path: Path, rows: Iterable[Dict[str, str]], fields: Sequence[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def add_other_rows(rows: Sequence[Dict[str, str]], other_ci: float) -> List[Dict[str, str]]:
    timestamps = sorted({row["datetime"] for row in rows})
    other_rows = []
    for timestamp in timestamps:
        other_rows.append(
            {
                "country": "Other",
                "zone": "GLOBAL_AVG",
                "datetime": timestamp,
                "carbonIntensity": f"{other_ci:.6f}",
                "carbonIntensityDirect": "",
                "carbonIntensityLifeCycle": f"{other_ci:.6f}",
                "isEstimated": "true",
                "estimationMethod": "GLOBAL_AVERAGE_PROXY",
                "dataSource": "Global average CI proxy",
            }
        )
    return sorted(list(rows) + other_rows, key=lambda row: (row["country"], row["datetime"]))


def write_summary(
    path: Path,
    rows_by_country: Dict[str, List[Dict[str, str]]],
    other_ci: float,
    other_source: str,
) -> None:
    fields = [
        "country",
        "zone",
        "table2SharePercent",
        "rowCount",
        "meanCarbonIntensity",
        "minCarbonIntensity",
        "maxCarbonIntensity",
        "otherCiSource",
    ]
    summary_rows = []
    for country, rows in rows_by_country.items():
        values = [float(row["carbonIntensity"]) for row in rows]
        zones = sorted({row["zone"] for row in rows})
        summary_rows.append(
            {
                "country": country,
                "zone": "|".join(zones),
                "table2SharePercent": f"{TABLE2_SOLAR_PRODUCTION_SHARE[country]:.6f}",
                "rowCount": str(len(values)),
                "meanCarbonIntensity": f"{statistics.fmean(values):.6f}",
                "minCarbonIntensity": f"{min(values):.6f}",
                "maxCarbonIntensity": f"{max(values):.6f}",
                "otherCiSource": "",
            }
        )
    summary_rows.append(
        {
            "country": "Other",
            "zone": "GLOBAL_AVG",
            "table2SharePercent": f"{TABLE2_SOLAR_PRODUCTION_SHARE['Other']:.6f}",
            "rowCount": "1 scalar replicated over timestamps",
            "meanCarbonIntensity": f"{other_ci:.6f}",
            "minCarbonIntensity": f"{other_ci:.6f}",
            "maxCarbonIntensity": f"{other_ci:.6f}",
            "otherCiSource": other_source,
        }
    )
    write_csv(path, summary_rows, fields)


def main() -> int:
    args = parse_args()
    input_dir = Path(args.input_dir)
    files = source_files(input_dir)
    if not files:
        raise SystemExit(f"No CN/IN/US/VN hourly exports found in {input_dir}")

    rows_by_country: Dict[str, List[Dict[str, str]]] = {}
    combined_rows: List[Dict[str, str]] = []
    years = set()
    out_dir = Path(args.out_dir)

    for path in files:
        zone, rows = read_export(path, args.ci_type)
        if not rows:
            raise SystemExit(f"No usable CI rows found in {path}")
        country = ZONE_TO_COUNTRY[zone]
        rows_by_country[country] = rows
        combined_rows.extend(rows)
        years.add(infer_year_from_rows(rows))

    if args.year is not None:
        year = args.year
    elif len(years) == 1:
        year = years.pop()
    else:
        raise SystemExit(f"Could not infer a single year from files: {sorted(years)}")

    all_values = [float(row["carbonIntensity"]) for row in combined_rows]
    if args.other_ci is None:
        other_ci = statistics.fmean(all_values)
        other_source = "mean of available CN/IN/US/VN region-hour CI values"
    else:
        other_ci = args.other_ci
        other_source = "user supplied scalar"

    for country, rows in rows_by_country.items():
        zones = sorted({row["zone"] for row in rows})
        zone_label = zones[0] if len(zones) == 1 else country.replace(" ", "_")
        write_csv(out_dir / f"electricitymaps_ci_{year}_{zone_label}.csv", rows, STANDARD_FIELDS)

    combined_rows = sorted(combined_rows, key=lambda row: (row["country"], row["datetime"]))
    combined_with_other = add_other_rows(combined_rows, other_ci)
    write_csv(out_dir / f"electricitymaps_ci_{year}_combined.csv", combined_rows, STANDARD_FIELDS)
    write_csv(
        out_dir / f"electricitymaps_ci_{year}_combined_with_other.csv",
        combined_with_other,
        STANDARD_FIELDS,
    )
    write_summary(
        out_dir / f"electricitymaps_ci_{year}_summary.csv",
        rows_by_country,
        other_ci,
        other_source,
    )

    print(f"Wrote standardized Electricity Maps CSVs to {out_dir}")
    print(f"Year: {year}")
    print(f"Other CI: {other_ci:.6f} gCO2eq/kWh ({other_source})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
