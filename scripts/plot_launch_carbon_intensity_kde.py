#!/usr/bin/env python3
"""Build the Falcon-9 launch-carbon-intensity KDE figure.

The density is derived from the same recent-year Falcon-9 payload-utilization
KDE used by ``plot_payload_utilization_kde.py``.  For full-utilization launch
intensity I0 and utilization U, launch intensity is I = I0 / U.
"""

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
DEFAULT_OUT_PDF = ROOT / "Figures" / "launch_carbon_intensity_kde.pdf"
DEFAULT_OUT_SVG = ROOT / "Figures" / "launch_carbon_intensity_kde.svg"
DEFAULT_OUT_PNG = ROOT / "Figures" / "launch_carbon_intensity_kde.png"
DEFAULT_OUT_CSV = ROOT / "data" / "launch_carbon_intensity_kde.csv"
DEFAULT_FULL_UTILIZATION_INTENSITY = 14.5


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create Falcon-9 launch-carbon-intensity KDE figure."
    )
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--out-pdf", type=Path, default=DEFAULT_OUT_PDF)
    parser.add_argument("--out-svg", type=Path, default=DEFAULT_OUT_SVG)
    parser.add_argument("--out-png", type=Path, default=DEFAULT_OUT_PNG)
    parser.add_argument("--out-density-csv", type=Path, default=DEFAULT_OUT_CSV)
    parser.add_argument("--grid-points", type=int, default=900)
    parser.add_argument("--hist-bins", type=int, default=38)
    parser.add_argument("--bandwidth-scale", type=float, default=1.0)
    parser.add_argument("--recent-years", type=int, default=3)
    parser.add_argument(
        "--full-utilization-intensity",
        type=float,
        default=DEFAULT_FULL_UTILIZATION_INTENSITY,
        help="Falcon-9 launch intensity at U=1, in kgCO2e/kg delivered payload.",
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


def gaussian_kde(values: Sequence[float], grid: Sequence[float], bandwidth: float) -> List[float]:
    coefficient = 1.0 / (len(values) * bandwidth * math.sqrt(2.0 * math.pi))
    densities: List[float] = []
    for point in grid:
        total = 0.0
        for value in values:
            z = (point - value) / bandwidth
            if -40.0 < z < 40.0:
                total += math.exp(-0.5 * z * z)
        densities.append(coefficient * total)
    return densities


def make_intensity_grid(
    intensities: Sequence[float],
    full_utilization_intensity: float,
    points: int,
    x_max: float | None,
) -> List[float]:
    if points < 2:
        raise SystemExit("--grid-points must be at least 2.")
    lower = full_utilization_intensity
    if x_max is not None:
        upper = x_max
    else:
        upper = max(
            percentile(intensities, 95) * 1.45,
            percentile(intensities, 90) * 1.80,
            full_utilization_intensity * 2.0,
        )
        upper = min(upper, max(intensities) * 1.08)
    if upper <= lower:
        raise SystemExit("--x-max must be larger than the full-utilization intensity.")
    step = (upper - lower) / (points - 1)
    return [lower + i * step for i in range(points)]


def transformed_intensity_density(
    utilization_values: Sequence[float],
    intensity_grid: Sequence[float],
    full_utilization_intensity: float,
    utilization_bandwidth: float,
) -> List[float]:
    utilization_grid = [full_utilization_intensity / x for x in intensity_grid]
    utilization_density = gaussian_kde(
        utilization_values, utilization_grid, utilization_bandwidth
    )
    density = [
        u_density * full_utilization_intensity / (x * x)
        for x, u_density in zip(intensity_grid, utilization_density)
    ]
    return density


def write_density_csv(
    path: Path,
    grid: Sequence[float],
    density: Sequence[float],
    utilization_bandwidth: float,
    sample_count: int,
    year_min: int,
    year_max: int,
    full_utilization_intensity: float,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "launchCarbonIntensityKgCO2ePerKg",
                "kdeDensity",
                "payloadUtilizationBandwidth",
                "sampleCount",
                "yearMin",
                "yearMax",
                "fullUtilizationIntensityKgCO2ePerKg",
            ]
        )
        for x, y in zip(grid, density):
            writer.writerow(
                [
                    f"{x:.6f}",
                    f"{y:.12g}",
                    f"{utilization_bandwidth:.9f}",
                    str(sample_count),
                    str(year_min),
                    str(year_max),
                    f"{full_utilization_intensity:.9f}",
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
    intensity_samples: Sequence[float],
    intensity_grid: Sequence[float],
    density: Sequence[float],
    hist_bins: int,
) -> None:
    configure_matplotlib()
    import matplotlib.pyplot as plt
    import numpy as np

    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    svg_path.parent.mkdir(parents=True, exist_ok=True)
    png_path.parent.mkdir(parents=True, exist_ok=True)

    color = "#0B559F"
    fig, ax = plt.subplots(figsize=(7.1, 3.4))
    bins = np.linspace(min(intensity_grid), max(intensity_grid), hist_bins + 1)
    counts, edges = np.histogram(intensity_samples, bins=bins)
    widths = np.diff(edges)
    heights = counts / (len(intensity_samples) * widths)
    ax.bar(
        edges[:-1],
        heights,
        width=widths,
        align="edge",
        color=color,
        alpha=0.23,
        edgecolor="none",
        label="Samples",
    )
    ax.fill_between(intensity_grid, density, color=color, alpha=0.13, linewidth=0)
    ax.plot(intensity_grid, density, color=color, linewidth=2.4, label="Falcon-9")
    ax.set_xlim(min(intensity_grid), max(intensity_grid))
    ax.set_xlabel(r"Launch carbon intensity (kgCO$_2$e/kg delivered payload)")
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


def main() -> int:
    args = parse_args()
    if args.full_utilization_intensity <= 0.0:
        raise SystemExit("--full-utilization-intensity must be positive.")

    utilization_values, min_year, max_year = read_utilization_values(
        args.input, args.recent_years
    )
    intensity_samples = [
        args.full_utilization_intensity / value for value in utilization_values
    ]
    utilization_bandwidth = silverman_bandwidth(
        utilization_values, args.bandwidth_scale
    )
    intensity_grid = make_intensity_grid(
        intensity_samples,
        args.full_utilization_intensity,
        args.grid_points,
        args.x_max,
    )
    density = transformed_intensity_density(
        utilization_values,
        intensity_grid,
        args.full_utilization_intensity,
        utilization_bandwidth,
    )
    write_density_csv(
        args.out_density_csv,
        intensity_grid,
        density,
        utilization_bandwidth,
        len(utilization_values),
        min_year,
        max_year,
        args.full_utilization_intensity,
    )
    write_figure(
        args.out_pdf,
        args.out_svg,
        args.out_png,
        intensity_samples,
        intensity_grid,
        density,
        args.hist_bins,
    )

    q = {p: percentile(intensity_samples, p) for p in (5, 20, 50, 80, 95)}
    print("Wrote:")
    print(f"  {args.out_pdf}")
    print(f"  {args.out_svg}")
    print(f"  {args.out_png}")
    print(f"  {args.out_density_csv}")
    print(
        f"Falcon-9 LEO-like {min_year}-{max_year}: n={len(utilization_values)}, "
        f"U bandwidth={utilization_bandwidth:.6f}, figure x-max={max(intensity_grid):.3f}"
    )
    print(
        "Launch intensity kgCO2e/kg percentiles "
        f"p5/p20/median/p80/p95 = {q[5]:.3f}/{q[20]:.3f}/"
        f"{q[50]:.3f}/{q[80]:.3f}/{q[95]:.3f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
