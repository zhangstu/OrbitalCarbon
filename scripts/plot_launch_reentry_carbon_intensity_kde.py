#!/usr/bin/env python3
"""Build combined Falcon-9 launch and re-entry carbon-intensity KDE figure."""

from __future__ import annotations

import argparse
import csv
import math
import os
import re
import statistics
from pathlib import Path
from typing import List, Sequence, Tuple


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "data" / "falcon9_payload_utilization_leo_percent.csv"
DEFAULT_OUT_PDF = ROOT / "Figures" / "launch_reentry_carbon_intensity_kde.pdf"
DEFAULT_OUT_SVG = ROOT / "Figures" / "launch_reentry_carbon_intensity_kde.svg"
DEFAULT_OUT_PNG = ROOT / "Figures" / "launch_reentry_carbon_intensity_kde.png"
DEFAULT_OUT_CSV = ROOT / "data" / "launch_reentry_carbon_intensity_kde.csv"
DEFAULT_LAUNCH_FULL_UTILIZATION_INTENSITY = 14.5
DEFAULT_PAYLOAD_CAPACITY_KG = 22800.0
DEFAULT_REENTERING_STAGE_MASS_KG = 5700.0
DEFAULT_REENTRY_FACTOR = 119.2


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create combined Falcon-9 launch/re-entry carbon-intensity KDE figure."
    )
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--out-pdf", type=Path, default=DEFAULT_OUT_PDF)
    parser.add_argument("--out-svg", type=Path, default=DEFAULT_OUT_SVG)
    parser.add_argument("--out-png", type=Path, default=DEFAULT_OUT_PNG)
    parser.add_argument("--out-density-csv", type=Path, default=DEFAULT_OUT_CSV)
    parser.add_argument("--grid-points", type=int, default=1200)
    parser.add_argument("--bandwidth-scale", type=float, default=1.0)
    parser.add_argument("--recent-years", type=int, default=3)
    parser.add_argument(
        "--launch-full-utilization-intensity",
        type=float,
        default=DEFAULT_LAUNCH_FULL_UTILIZATION_INTENSITY,
        help="Falcon-9 launch intensity at U=1, in kgCO2e/kg delivered payload.",
    )
    parser.add_argument(
        "--payload-capacity-kg",
        type=float,
        default=DEFAULT_PAYLOAD_CAPACITY_KG,
        help="Falcon-9 payload capacity used to convert utilization to delivered payload.",
    )
    parser.add_argument(
        "--reentering-stage-mass-kg",
        type=float,
        default=DEFAULT_REENTERING_STAGE_MASS_KG,
        help="Falcon-9 second-stage plus fairing re-entering mass.",
    )
    parser.add_argument(
        "--reentry-factor",
        type=float,
        default=DEFAULT_REENTRY_FACTOR,
        help="Re-entry carbon factor in kgCO2e/kg re-entering mass.",
    )
    parser.add_argument("--x-max", type=float, default=None)
    return parser.parse_args()


def launch_year(launch_date: str) -> int | None:
    match = re.search(r"(20\d{2})", launch_date)
    if match is None:
        return None
    return int(match.group(1))


def read_utilization_values(path: Path, recent_years: int) -> Tuple[List[float], int, int]:
    rows: List[Tuple[int, float]] = []
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise SystemExit(f"CSV has no header: {path}")
        for row in reader:
            if row.get("Orbit_Class", "") != "LEO-like":
                continue
            year = launch_year(row.get("Launch_Date", ""))
            if year is None:
                continue
            try:
                utilization = float(row["Payload_Utilization"])
            except (KeyError, ValueError):
                continue
            if math.isfinite(utilization) and 0.0 < utilization <= 1.0:
                rows.append((year, utilization))
    if len(rows) < 2:
        raise SystemExit(f"Need at least two LEO-like utilization values from {path}")
    if recent_years <= 0:
        raise SystemExit("--recent-years must be positive.")
    max_year = max(year for year, _ in rows)
    min_year = max_year - recent_years + 1
    values = [value for year, value in rows if year >= min_year]
    if len(values) < 2:
        raise SystemExit(
            f"Need at least two LEO-like utilization values for {min_year}-{max_year} from {path}"
        )
    return values, min_year, max_year


def percentile(values: Sequence[float], p: float) -> float:
    ordered = sorted(values)
    if not ordered:
        raise ValueError("percentile() received no values")
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * p / 100.0
    lo = int(rank)
    hi = min(lo + 1, len(ordered) - 1)
    frac = rank - lo
    return ordered[lo] * (1.0 - frac) + ordered[hi] * frac


def silverman_bandwidth(values: Sequence[float], scale: float) -> float:
    std = statistics.pstdev(values)
    if std <= 0.0:
        std = 0.01
    return max(scale * 1.06 * std * (len(values) ** (-0.2)), 1e-9)


def gaussian_kde_at(values: Sequence[float], point: float, bandwidth: float) -> float:
    coefficient = 1.0 / (len(values) * bandwidth * math.sqrt(2.0 * math.pi))
    total = 0.0
    for value in values:
        z = (point - value) / bandwidth
        if -40.0 < z < 40.0:
            total += math.exp(-0.5 * z * z)
    return coefficient * total


def transformed_reciprocal_density(
    utilization_values: Sequence[float],
    intensity_grid: Sequence[float],
    offset: float,
    coefficient: float,
    utilization_bandwidth: float,
) -> List[float]:
    density: List[float] = []
    for intensity in intensity_grid:
        shifted = intensity - offset
        if shifted <= 0.0:
            density.append(0.0)
            continue
        utilization = coefficient / shifted
        if utilization <= 0.0 or utilization > 1.0:
            density.append(0.0)
            continue
        u_density = gaussian_kde_at(
            utilization_values, utilization, utilization_bandwidth
        )
        density.append(u_density * coefficient / (shifted * shifted))
    return density


def make_grid(
    launch_samples: Sequence[float],
    reentry_samples: Sequence[float],
    launch_min: float,
    reentry_min: float,
    points: int,
    x_max: float | None,
) -> List[float]:
    if points < 2:
        raise SystemExit("--grid-points must be at least 2.")
    lower = min(launch_min, reentry_min)
    if x_max is not None:
        upper = x_max
    else:
        upper = max(
            percentile(launch_samples, 95) * 1.45,
            percentile(launch_samples, 90) * 1.80,
            percentile(reentry_samples, 95) * 1.25,
            percentile(reentry_samples, 90) * 1.45,
            reentry_min * 1.30,
            launch_min * 2.0,
        )
        upper = min(upper, max(launch_samples + reentry_samples) * 1.08)
    if upper <= lower:
        raise SystemExit("--x-max must be larger than the minimum intensity.")
    step = (upper - lower) / (points - 1)
    return [lower + i * step for i in range(points)]


def write_density_csv(
    path: Path,
    grid: Sequence[float],
    launch_density: Sequence[float],
    reentry_density: Sequence[float],
    utilization_bandwidth: float,
    sample_count: int,
    year_min: int,
    year_max: int,
    launch_coefficient: float,
    reentry_offset: float,
    reentry_coefficient: float,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "series",
                "carbonIntensityKgCO2ePerKg",
                "kdeDensity",
                "payloadUtilizationBandwidth",
                "sampleCount",
                "yearMin",
                "yearMax",
                "transformOffset",
                "transformCoefficient",
            ]
        )
        for series, density, offset, coefficient in (
            ("Launch", launch_density, 0.0, launch_coefficient),
            ("Re-entry", reentry_density, reentry_offset, reentry_coefficient),
        ):
            for x, y in zip(grid, density):
                writer.writerow(
                    [
                        series,
                        f"{x:.6f}",
                        f"{y:.12g}",
                        f"{utilization_bandwidth:.9f}",
                        str(sample_count),
                        str(year_min),
                        str(year_max),
                        f"{offset:.9f}",
                        f"{coefficient:.9f}",
                    ]
                )


def configure_matplotlib() -> None:
    cache_dir = Path(os.environ.get("TMPDIR", "/private/tmp")) / "aaai-27-SDCcarbon-matplotlib"
    os.environ.setdefault("XDG_CACHE_HOME", str(cache_dir / "xdg"))
    os.environ.setdefault("MPLCONFIGDIR", str(cache_dir))
    cache_dir.mkdir(parents=True, exist_ok=True)
    import matplotlib

    matplotlib.use("Agg")


def write_figure(
    pdf_path: Path,
    svg_path: Path,
    png_path: Path,
    intensity_grid: Sequence[float],
    launch_density: Sequence[float],
    reentry_density: Sequence[float],
) -> None:
    configure_matplotlib()
    import matplotlib.pyplot as plt

    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    svg_path.parent.mkdir(parents=True, exist_ok=True)
    png_path.parent.mkdir(parents=True, exist_ok=True)

    launch_color = "#0B559F"
    reentry_color = "#A23E2A"
    fig, ax = plt.subplots(figsize=(7.2, 3.5))
    ax.fill_between(intensity_grid, launch_density, color=launch_color, alpha=0.10)
    ax.plot(
        intensity_grid,
        launch_density,
        color=launch_color,
        linewidth=2.5,
        label="Launch",
    )
    ax.fill_between(intensity_grid, reentry_density, color=reentry_color, alpha=0.10)
    ax.plot(
        intensity_grid,
        reentry_density,
        color=reentry_color,
        linewidth=2.5,
        label="Re-entry",
    )
    ax.set_xlim(min(intensity_grid), max(intensity_grid))
    ax.set_ylim(bottom=0.0)
    ax.set_xlabel(r"Carbon intensity (kgCO$_2$e/kg delivered payload)")
    ax.set_ylabel("Probability density")
    ax.legend(frameon=False, loc="upper right")
    ax.tick_params(direction="out", length=3.5, width=0.8)
    for spine in ax.spines.values():
        spine.set_linewidth(0.9)
        spine.set_color("#111111")
    fig.tight_layout(pad=0.6)
    fig.savefig(pdf_path)
    fig.savefig(svg_path)
    fig.savefig(png_path, dpi=300)
    plt.close(fig)


def print_quantiles(label: str, samples: Sequence[float]) -> None:
    q = {p: percentile(samples, p) for p in (5, 20, 50, 80, 95)}
    print(
        f"{label} kgCO2e/kg percentiles p5/p20/median/p80/p95 = "
        f"{q[5]:.3f}/{q[20]:.3f}/{q[50]:.3f}/{q[80]:.3f}/{q[95]:.3f}"
    )


def main() -> int:
    args = parse_args()
    if args.launch_full_utilization_intensity <= 0.0:
        raise SystemExit("--launch-full-utilization-intensity must be positive.")
    if args.payload_capacity_kg <= 0.0:
        raise SystemExit("--payload-capacity-kg must be positive.")
    if args.reentering_stage_mass_kg <= 0.0:
        raise SystemExit("--reentering-stage-mass-kg must be positive.")
    if args.reentry_factor <= 0.0:
        raise SystemExit("--reentry-factor must be positive.")

    utilization_values, min_year, max_year = read_utilization_values(
        args.input, args.recent_years
    )
    utilization_bandwidth = silverman_bandwidth(
        utilization_values, args.bandwidth_scale
    )
    launch_coefficient = args.launch_full_utilization_intensity
    reentry_offset = args.reentry_factor
    reentry_coefficient = (
        args.reentry_factor
        * args.reentering_stage_mass_kg
        / args.payload_capacity_kg
    )
    launch_samples = [launch_coefficient / value for value in utilization_values]
    reentry_samples = [
        reentry_offset + reentry_coefficient / value
        for value in utilization_values
    ]
    intensity_grid = make_grid(
        launch_samples,
        reentry_samples,
        launch_coefficient,
        reentry_offset + reentry_coefficient,
        args.grid_points,
        args.x_max,
    )
    launch_density = transformed_reciprocal_density(
        utilization_values,
        intensity_grid,
        0.0,
        launch_coefficient,
        utilization_bandwidth,
    )
    reentry_density = transformed_reciprocal_density(
        utilization_values,
        intensity_grid,
        reentry_offset,
        reentry_coefficient,
        utilization_bandwidth,
    )
    write_density_csv(
        args.out_density_csv,
        intensity_grid,
        launch_density,
        reentry_density,
        utilization_bandwidth,
        len(utilization_values),
        min_year,
        max_year,
        launch_coefficient,
        reentry_offset,
        reentry_coefficient,
    )
    write_figure(
        args.out_pdf,
        args.out_svg,
        args.out_png,
        intensity_grid,
        launch_density,
        reentry_density,
    )

    print("Wrote:")
    print(f"  {args.out_pdf}")
    print(f"  {args.out_svg}")
    print(f"  {args.out_png}")
    print(f"  {args.out_density_csv}")
    print(
        f"Falcon-9 LEO-like {min_year}-{max_year}: n={len(utilization_values)}, "
        f"U bandwidth={utilization_bandwidth:.6f}, figure x-max={max(intensity_grid):.3f}"
    )
    print_quantiles("Launch intensity", launch_samples)
    print_quantiles("Re-entry intensity", reentry_samples)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
