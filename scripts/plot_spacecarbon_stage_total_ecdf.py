#!/usr/bin/env python3
"""Plot OrbitalCarbon manufacturing and launch stage-total distributions.

The ECDF uses the same 50,000 KDE realizations as Table 7.  Components are
summed within each realization before the stage distributions and quantiles
are calculated.  A logarithmic carbon axis preserves the launch distribution's
long upper tail without applying a second density smoother.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Dict, Mapping, Sequence

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import LogFormatterMathtext, LogLocator

from compute_table7_empirical_kde import (
    BASE_SEED,
    SAMPLE_COUNT,
    build_draw_sequences,
    load_empirical_inputs,
    percentile,
)
from plot_component_manufacturing_launch_share import (
    COMPONENTS,
    stage_samples,
)


ROOT = Path(__file__).resolve().parents[1]
OUT_DATA = ROOT / "data" / "evaluation_table7"
OUT_FIG = ROOT / "Figures"
PERCENTILES = (5, 20, 50, 80, 95)

STAGES = {
    "Manufacturing": {
        "metric": "manufacturing_tco2e",
        "color": "#111111",
        "linestyle": "-",
        "marker": "o",
    },
    "Launch": {
        "metric": "launch_tco2e",
        "color": "#666666",
        "linestyle": (0, (4.0, 2.0)),
        "marker": "s",
    },
}


def compute_stage_draws() -> Dict[str, list[float]]:
    """Recreate paired OrbitalCarbon draws and aggregate components by stage."""
    empirical = load_empirical_inputs()
    _, kde_draws, _ = build_draw_sequences(empirical)
    component_samples = stage_samples(kde_draws, empirical)

    stages: Dict[str, list[float]] = {}
    for stage, style in STAGES.items():
        metric = str(style["metric"])
        stages[stage] = [
            sum(
                component_samples[component][metric][index]
                for component in COMPONENTS
            )
            for index in range(SAMPLE_COUNT)
        ]
    stages["Total"] = [
        manufacturing + launch
        for manufacturing, launch in zip(
            stages["Manufacturing"],
            stages["Launch"],
        )
    ]
    return stages


def summarize(
    stage_draws: Mapping[str, Sequence[float]],
) -> list[dict[str, float | int | str]]:
    rows: list[dict[str, float | int | str]] = []
    for stage in ("Manufacturing", "Launch", "Total"):
        values = stage_draws[stage]
        row: dict[str, float | int | str] = {
            "source": "OrbitalCarbon",
            "stage": stage,
            "sample_count": len(values),
        }
        for level in PERCENTILES:
            row[f"p{level}_tco2e"] = percentile(values, level)
        row["p99_tco2e"] = percentile(values, 99)
        row["p99_9_tco2e"] = percentile(values, 99.9)
        row["maximum_tco2e"] = max(values)
        rows.append(row)
    return rows


def write_draws(
    stage_draws: Mapping[str, Sequence[float]],
) -> Path:
    OUT_DATA.mkdir(parents=True, exist_ok=True)
    path = OUT_DATA / "spacecarbon_stage_total_realizations.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            (
                "realization_id",
                "manufacturing_tco2e",
                "launch_tco2e",
                "total_tco2e",
                "manufacturing_share_percent",
                "launch_share_percent",
            )
        )
        for index, (manufacturing, launch, total) in enumerate(
            zip(
                stage_draws["Manufacturing"],
                stage_draws["Launch"],
                stage_draws["Total"],
            ),
            start=1,
        ):
            manufacturing_share = manufacturing / total * 100.0
            writer.writerow(
                (
                    index,
                    f"{manufacturing:.9f}",
                    f"{launch:.9f}",
                    f"{total:.9f}",
                    f"{manufacturing_share:.9f}",
                    f"{100.0 - manufacturing_share:.9f}",
                )
            )
    return path


def write_summary(
    rows: Sequence[Mapping[str, float | int | str]],
) -> Path:
    path = OUT_DATA / "spacecarbon_stage_total_distribution_summary.csv"
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    key: (
                        f"{value:.9f}"
                        if isinstance(value, float)
                        else value
                    )
                    for key, value in row.items()
                }
            )
    return path


def ecdf_curve(
    values: Sequence[float],
    point_count: int = 5000,
) -> tuple[np.ndarray, np.ndarray]:
    """Return a compact, deterministic quantile representation of an ECDF."""
    probabilities = np.linspace(0.0, 1.0, point_count)
    quantiles = np.quantile(
        np.asarray(values, dtype=float),
        probabilities,
        method="linear",
    )
    return quantiles, probabilities


def plot(
    stage_draws: Mapping[str, Sequence[float]],
    summaries: Sequence[Mapping[str, float | int | str]],
) -> Dict[str, Path]:
    OUT_FIG.mkdir(parents=True, exist_ok=True)
    matplotlib.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
            "font.size": 8.0,
            "axes.labelsize": 9.0,
            "xtick.labelsize": 8.0,
            "ytick.labelsize": 8.0,
            "legend.fontsize": 7.5,
            "figure.dpi": 300,
            "savefig.dpi": 300,
            "savefig.bbox": "tight",
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
        }
    )

    summary_by_stage = {
        str(row["stage"]): row for row in summaries
    }
    fig, ax = plt.subplots(figsize=(3.35, 2.68))

    ax.axhspan(0.05, 0.95, color="#F3F3F3", zorder=0)
    for probability in (0.05, 0.50, 0.95):
        ax.axhline(
            probability,
            color="#B8B8B8" if probability != 0.50 else "#909090",
            linewidth=0.45 if probability != 0.50 else 0.60,
            linestyle=(0, (2.0, 2.0)),
            zorder=1,
        )

    for stage, style in STAGES.items():
        x_values, probabilities = ecdf_curve(stage_draws[stage])
        summary = summary_by_stage[stage]
        ax.plot(
            x_values,
            probabilities,
            color=str(style["color"]),
            linestyle=style["linestyle"],
            linewidth=1.15,
            label=f"{stage} (P50={float(summary['p50_tco2e']):.2f})",
            zorder=3,
        )
        quantile_x = np.array(
            [
                float(summary["p5_tco2e"]),
                float(summary["p50_tco2e"]),
                float(summary["p95_tco2e"]),
            ]
        )
        quantile_y = np.array((0.05, 0.50, 0.95))
        ax.scatter(
            quantile_x[[0, 2]],
            quantile_y[[0, 2]],
            marker=str(style["marker"]),
            s=15,
            facecolor="#FFFFFF",
            edgecolor=str(style["color"]),
            linewidth=0.75,
            zorder=5,
        )
        ax.scatter(
            quantile_x[1],
            quantile_y[1],
            marker=str(style["marker"]),
            s=24,
            facecolor=str(style["color"]),
            edgecolor="#FFFFFF",
            linewidth=0.55,
            zorder=6,
        )

    all_stage_values = [
        value
        for stage in ("Manufacturing", "Launch")
        for value in stage_draws[stage]
    ]
    positive_minimum = min(all_stage_values)
    positive_maximum = max(all_stage_values)
    lower_limit = positive_minimum * 0.92
    upper_limit = positive_maximum * 1.12

    ax.set_xscale("log")
    ax.set_xlim(lower_limit, upper_limit)
    ax.set_ylim(0, 1.005)
    ax.set_xlabel(r"Stage-total carbon (tCO$_2$e, log scale)")
    ax.set_ylabel("Cumulative probability")
    ax.set_yticks((0.0, 0.05, 0.50, 0.95, 1.0))
    ax.set_yticklabels(("0", "5%", "50%", "95%", "100%"))
    ax.xaxis.set_major_locator(LogLocator(base=10.0))
    ax.xaxis.set_major_formatter(LogFormatterMathtext(base=10.0))
    ax.grid(
        axis="x",
        which="major",
        color="#D0D0D0",
        linewidth=0.4,
        zorder=0,
    )
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_linewidth(0.8)
    ax.spines["bottom"].set_linewidth(0.8)
    ax.tick_params(axis="both", width=0.7, length=3)
    ax.legend(
        loc="lower right",
        frameon=True,
        fancybox=False,
        framealpha=0.94,
        facecolor="#FFFFFF",
        edgecolor="#666666",
        borderpad=0.35,
        handlelength=2.3,
        labelspacing=0.25,
    )

    manufacturing = summary_by_stage["Manufacturing"]
    launch = summary_by_stage["Launch"]
    interval_text = (
        "P5–P50–P95 (tCO$_2$e)\n"
        f"M: {float(manufacturing['p5_tco2e']):.2f}–"
        f"{float(manufacturing['p50_tco2e']):.2f}–"
        f"{float(manufacturing['p95_tco2e']):.2f}\n"
        f"L: {float(launch['p5_tco2e']):.2f}–"
        f"{float(launch['p50_tco2e']):.2f}–"
        f"{float(launch['p95_tco2e']):.2f}"
    )
    ax.text(
        0.985,
        0.34,
        interval_text,
        transform=ax.transAxes,
        ha="right",
        va="top",
        fontsize=6.8,
        linespacing=1.15,
        bbox={
            "boxstyle": "square,pad=0.25",
            "facecolor": "#FFFFFF",
            "edgecolor": "#777777",
            "linewidth": 0.45,
            "alpha": 0.94,
        },
        zorder=7,
    )

    fig.subplots_adjust(
        left=0.19,
        right=0.985,
        top=0.97,
        bottom=0.19,
    )

    stem = OUT_FIG / "spacecarbon_stage_total_ecdf"
    paths: Dict[str, Path] = {}
    for extension in ("pdf", "png", "svg"):
        path = stem.with_suffix(f".{extension}")
        fig.savefig(path, dpi=300, pad_inches=0.02)
        paths[extension] = path
    plt.close(fig)
    return paths


def write_metadata(
    draws_path: Path,
    summary_path: Path,
    figure_paths: Mapping[str, Path],
    summaries: Sequence[Mapping[str, float | int | str]],
) -> Path:
    summary_by_stage = {
        str(row["stage"]): row for row in summaries
    }
    metadata = {
        "model": "OrbitalCarbon",
        "sample_count": SAMPLE_COUNT,
        "base_seed": BASE_SEED,
        "scope": ["manufacturing", "launch"],
        "distribution": (
            "ECDF of realization-wise aggregate stage totals on a logarithmic "
            "carbon axis"
        ),
        "source": (
            "The OrbitalCarbon KDE path and inputs recorded in "
            "data/evaluation_table7/table7_empirical_kde_metadata.json"
        ),
        "draws_csv": str(draws_path.relative_to(ROOT)),
        "summary_csv": str(summary_path.relative_to(ROOT)),
        "figures": {
            extension: str(path.relative_to(ROOT))
            for extension, path in figure_paths.items()
        },
        "manufacturing": {
            key: value
            for key, value in summary_by_stage["Manufacturing"].items()
            if key not in {"source", "stage"}
        },
        "launch": {
            key: value
            for key, value in summary_by_stage["Launch"].items()
            if key not in {"source", "stage"}
        },
        "caption_claim": (
            "Manufacturing is tightly concentrated around 8.55 tCO2e, while "
            "launch has a median of 11.19 tCO2e and a pronounced right tail "
            "driven by low payload-utilization realizations."
        ),
        "caption_note": (
            "Curves show ECDFs of aggregate stage totals across 50,000 "
            "OrbitalCarbon KDE realizations after summing the five components "
            "within each realization. Filled markers indicate P50 and open "
            "markers indicate P5 and P95. The carbon axis is logarithmic, "
            "and the ranges are model-realization "
            "percentiles rather than confidence intervals."
        ),
        "limitations": [
            "The extreme launch tail reflects KDE draws near zero payload "
            "utilization and should be interpreted as modeled tail exposure, "
            "not a frequent operating condition.",
            "An ECDF displays aggregate stage distributions; component "
            "composition remains in the separate stacked-bar figure.",
        ],
    }
    path = OUT_DATA / "spacecarbon_stage_total_ecdf_metadata.json"
    path.write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return path


def main() -> None:
    stage_draws = compute_stage_draws()
    summaries = summarize(stage_draws)
    draws_path = write_draws(stage_draws)
    summary_path = write_summary(summaries)
    figure_paths = plot(stage_draws, summaries)
    metadata_path = write_metadata(
        draws_path,
        summary_path,
        figure_paths,
        summaries,
    )

    print(f"Wrote {draws_path}")
    print(f"Wrote {summary_path}")
    print(f"Wrote {metadata_path}")
    for path in figure_paths.values():
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
