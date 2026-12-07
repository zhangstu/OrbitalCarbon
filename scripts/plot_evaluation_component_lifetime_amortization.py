#!/usr/bin/env python3
"""Plot annualized lifecycle carbon versus assumed component lifetime.

For component i and assumed lifetime L, the annualized embodied carbon is

    A_i(L) = C_i^lifecycle / L,

where lifecycle carbon is the joint Monte Carlo sum of manufacturing, launch,
and re-entry emissions produced by ``compute_evaluation_table.py``. The plot
shows the median and a P5--P95 uncertainty band for each top-level component.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Dict, Mapping

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import MultipleLocator


ROOT = Path(__file__).resolve().parents[1]
INPUT = (
    ROOT
    / "data"
    / "evaluation_table3"
    / "component_lifecycle_percentile_values.csv"
)
OUT_DATA = ROOT / "data" / "evaluation_table3"
OUT_FIG = ROOT / "Figures"

COMPONENTS = (
    "Radiative cooling",
    "Satellite bus and communication",
    "Computing system",
    "Solar array",
    "Battery",
)
LIFETIMES = np.arange(1, 6, dtype=float)

PERCENTILE_COLUMNS = {
    "p5": "spacecarbon_p5_tco2e",
    "p20": "spacecarbon_p20_tco2e",
    "median": "spacecarbon_median_tco2e",
    "p80": "spacecarbon_p80_tco2e",
    "p95": "spacecarbon_p95_tco2e",
}

DISPLAY_LABELS = {
    "Radiative cooling": "Radiative cooling",
    "Satellite bus and communication": "Bus + communication",
    "Computing system": "Computing system",
    "Solar array": "Solar array",
    "Battery": "Battery",
}

COLORS = {
    "Radiative cooling": "#111111",
    "Satellite bus and communication": "#59636E",
    "Computing system": "#1F5AA6",
    "Solar array": "#D07A00",
    "Battery": "#248A5B",
}

LINESTYLES = {
    "Radiative cooling": "-",
    "Satellite bus and communication": (0, (4, 2)),
    "Computing system": "-.",
    "Solar array": (0, (2, 1)),
    "Battery": (0, (1, 1)),
}


def read_lifecycle_percentiles() -> Dict[str, Dict[str, float]]:
    if not INPUT.exists():
        raise FileNotFoundError(
            f"Missing {INPUT}. Run scripts/compute_evaluation_table.py first."
        )
    rows: Dict[str, Dict[str, float]] = {}
    with INPUT.open(newline="") as f:
        for row in csv.DictReader(f):
            component = row["component"]
            if component not in COMPONENTS:
                continue
            rows[component] = {
                percentile: float(row[column])
                for percentile, column in PERCENTILE_COLUMNS.items()
            }
    missing = set(COMPONENTS) - set(rows)
    if missing:
        raise ValueError(f"Missing component rows in {INPUT}: {sorted(missing)}")
    return rows


def write_annualized_values(
    lifecycle_percentiles: Mapping[str, Mapping[str, float]],
) -> Path:
    OUT_DATA.mkdir(parents=True, exist_ok=True)
    path = OUT_DATA / "component_lifetime_annualized_carbon.csv"
    fieldnames = [
        "component",
        "lifetime_years",
        "p5_tco2e_per_year",
        "p20_tco2e_per_year",
        "median_tco2e_per_year",
        "p80_tco2e_per_year",
        "p95_tco2e_per_year",
    ]
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for component in COMPONENTS:
            for lifetime in LIFETIMES.astype(int):
                values = lifecycle_percentiles[component]
                writer.writerow(
                    {
                        "component": component,
                        "lifetime_years": lifetime,
                        **{
                            f"{percentile}_tco2e_per_year": (
                                f"{values[percentile] / lifetime:.9f}"
                            )
                            for percentile in PERCENTILE_COLUMNS
                        },
                    }
                )
    return path


def write_calculation_record(
    lifecycle_percentiles: Mapping[str, Mapping[str, float]],
) -> Path:
    path = OUT_DATA / "component_lifetime_amortization.md"
    lines = [
        "# Component Lifetime Carbon Amortization",
        "",
        "This file records the calculation used by "
        "`scripts/plot_evaluation_component_lifetime_amortization.py`.",
        "",
        "## Definition",
        "",
        "For component `i` and assumed service lifetime `L`, annualized embodied "
        "carbon is `A_i(L) = C_i^lifecycle / L`.",
        "",
        "- `C_i^lifecycle` is the joint Monte Carlo sum of manufacturing, launch, "
        "and re-entry carbon for that component.",
        "- The same realization is summed before percentiles are calculated, so "
        "dependence through payload utilization is preserved.",
        "- The figure reports the median as a line and P5--P95 as a shaded band.",
        "- Lifetimes span 1--5 years. Annualization allocates one lifecycle "
        "footprint over the assumed lifetime; it does not model replacement cycles.",
        "- Units are tCO2e per year.",
        "",
        "## Lifecycle Carbon Before Annualization",
        "",
        "| Component | P5 | P20 | Median | P80 | P95 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for component in COMPONENTS:
        values = lifecycle_percentiles[component]
        lines.append(
            f"| {component} | {values['p5']:.3f} | {values['p20']:.3f} | "
            f"{values['median']:.3f} | {values['p80']:.3f} | "
            f"{values['p95']:.3f} |"
        )
    lines.extend(
        [
            "",
            "The complete 1--5 year values are in "
            "`data/evaluation_table3/component_lifetime_annualized_carbon.csv`.",
            "",
            "## Output Figures",
            "",
            "- `Figures/evaluation_component_lifetime_amortization.pdf` (wide)",
            "- `Figures/evaluation_component_lifetime_amortization_column.pdf` "
            "(AAAI column layout)",
            "- PNG and SVG versions of both layouts are generated alongside the PDFs.",
            "",
        ]
    )
    path.write_text("\n".join(lines))
    return path


def draw_axes(
    ax: plt.Axes,
    lifecycle_percentiles: Mapping[str, Mapping[str, float]],
    *,
    compact: bool,
) -> None:
    for component in COMPONENTS:
        values = lifecycle_percentiles[component]
        color = COLORS[component]
        ax.fill_between(
            LIFETIMES,
            values["p5"] / LIFETIMES,
            values["p95"] / LIFETIMES,
            color=color,
            alpha=0.075,
            linewidth=0,
        )
        ax.plot(
            LIFETIMES,
            values["median"] / LIFETIMES,
            color=color,
            linestyle=LINESTYLES[component],
            linewidth=1.7 if compact else 2.2,
            label=DISPLAY_LABELS[component],
        )

    ax.set_xlim(1, 5)
    ax.set_ylim(bottom=0)
    ax.set_xticks(np.arange(1, 6))
    ax.set_xlabel("Assumed service lifetime (years)")
    ax.set_ylabel(
        r"Annualized carbon (tCO$_2$e/year)"
        if compact
        else r"Annualized lifecycle carbon (tCO$_2$e/year)"
    )
    ax.yaxis.set_major_locator(MultipleLocator(10))
    ax.yaxis.set_minor_locator(MultipleLocator(5))
    for spine in ax.spines.values():
        spine.set_visible(True)
        spine.set_color("#111111")
        spine.set_linewidth(0.8)
    ax.legend(
        loc="upper right",
        ncol=1,
        frameon=False,
        fontsize=6.4 if compact else 8,
        handlelength=2.5 if compact else 3.0,
        borderpad=0.35 if compact else 0.5,
        labelspacing=0.3 if compact else 0.5,
    )


def save_figure(
    lifecycle_percentiles: Mapping[str, Mapping[str, float]],
    *,
    figsize: tuple[float, float],
    stem_name: str,
    compact: bool,
) -> None:
    font_sizes = (
        {
            "font.size": 7,
            "axes.labelsize": 7.5,
            "xtick.labelsize": 6.5,
            "ytick.labelsize": 6.5,
        }
        if compact
        else {
            "font.size": 9,
            "axes.labelsize": 10,
            "xtick.labelsize": 8.5,
            "ytick.labelsize": 8.5,
        }
    )
    with plt.rc_context(font_sizes):
        fig, ax = plt.subplots(figsize=figsize, constrained_layout=True)
        draw_axes(ax, lifecycle_percentiles, compact=compact)
        stem = OUT_FIG / stem_name
        for extension in ("pdf", "png", "svg"):
            fig.savefig(stem.with_suffix(f".{extension}"), dpi=300)
        plt.close(fig)


def plot(
    lifecycle_percentiles: Mapping[str, Mapping[str, float]],
) -> None:
    OUT_FIG.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
        }
    )
    save_figure(
        lifecycle_percentiles,
        figsize=(7.15, 3.0),
        stem_name="evaluation_component_lifetime_amortization",
        compact=False,
    )
    save_figure(
        lifecycle_percentiles,
        figsize=(3.35, 2.05),
        stem_name="evaluation_component_lifetime_amortization_column",
        compact=True,
    )


def main() -> None:
    lifecycle_percentiles = read_lifecycle_percentiles()
    annualized_path = write_annualized_values(lifecycle_percentiles)
    record_path = write_calculation_record(lifecycle_percentiles)
    plot(lifecycle_percentiles)
    print(f"Wrote {annualized_path}")
    print(f"Wrote {record_path}")
    print(f"Wrote figures under {OUT_FIG}")


if __name__ == "__main__":
    main()
