#!/usr/bin/env python3
"""Plot OrbitalCarbon's manufacturing and launch component breakdown.

The figure reuses the 50,000 OrbitalCarbon KDE draws from Table 7.  For every
realization, it first aggregates the five modeled components into
manufacturing and launch totals.  Overall and within-stage shares are then
computed realization by realization before their medians are reported.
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
from matplotlib.patches import Patch
from matplotlib.ticker import MultipleLocator

from compute_table7_empirical_kde import (
    BASE_SEED,
    SAMPLE_COUNT,
    build_draw_sequences,
    load_empirical_inputs,
    percentile,
)
from plot_component_manufacturing_launch_share import stage_samples


ROOT = Path(__file__).resolve().parents[1]
OUT_DATA = ROOT / "data" / "evaluation_table7"
OUT_FIG = ROOT / "Figures"

COMPONENTS = (
    "Solar array",
    "Computing HW",
    "Cooling",
    "Battery",
    "Bus+comm.",
)

DISPLAY_LABELS = {
    "Solar array": "Solar",
    "Computing HW": "Computing",
    "Cooling": "Cooling",
    "Battery": "Battery",
    "Bus+comm.": "Bus + comm.",
}

STAGES = (
    ("Manufacturing", "manufacturing_tco2e"),
    ("Launch", "launch_tco2e"),
)

# Grayscale and hatching follow the visual language of the supplied example
# and remain distinguishable in monochrome printing.
STYLES = {
    "Solar array": {
        "facecolor": "#C9C9C9",
        "hatch": None,
        "textcolor": "#111111",
    },
    "Computing HW": {
        "facecolor": "#969696",
        "hatch": None,
        "textcolor": "#111111",
    },
    "Cooling": {
        "facecolor": "#FFFFFF",
        "hatch": "////",
        "textcolor": "#111111",
    },
    "Battery": {
        "facecolor": "#3F3F3F",
        "hatch": None,
        "textcolor": "#FFFFFF",
    },
    "Bus+comm.": {
        "facecolor": "#FFFFFF",
        "hatch": "..",
        "textcolor": "#111111",
    },
}


def median(values: Sequence[float]) -> float:
    """Return the same linearly interpolated P50 used for Table 7."""
    return percentile(values, 50)


def compute_breakdown() -> tuple[
    list[dict[str, float | str]],
    dict[str, float],
]:
    """Recreate the OrbitalCarbon path and summarize realization-wise shares."""
    empirical = load_empirical_inputs()
    _, kde_draws, _ = build_draw_sequences(empirical)
    samples = stage_samples(kde_draws, empirical)

    stage_totals: Dict[str, list[float]] = {}
    for _, metric in STAGES:
        stage_totals[metric] = [
            sum(samples[component][metric][index] for component in COMPONENTS)
            for index in range(SAMPLE_COUNT)
        ]

    manufacturing_totals = stage_totals["manufacturing_tco2e"]
    launch_totals = stage_totals["launch_tco2e"]
    joint_totals = [
        manufacturing + launch
        for manufacturing, launch in zip(
            manufacturing_totals,
            launch_totals,
        )
    ]
    manufacturing_overall_shares = [
        manufacturing / total * 100.0
        for manufacturing, total in zip(manufacturing_totals, joint_totals)
    ]
    manufacturing_overall_share = median(manufacturing_overall_shares)

    raw_share_medians: Dict[str, Dict[str, float]] = {
        metric: {} for _, metric in STAGES
    }
    marginal_component_medians: Dict[str, Dict[str, float]] = {
        metric: {} for _, metric in STAGES
    }
    for component in COMPONENTS:
        for _, metric in STAGES:
            component_values = samples[component][metric]
            marginal_component_medians[metric][component] = median(
                component_values
            )
            realization_shares = [
                value / total * 100.0
                for value, total in zip(
                    component_values,
                    stage_totals[metric],
                )
            ]
            raw_share_medians[metric][component] = median(
                realization_shares
            )

    # Component-wise medians of compositional shares need not add to exactly
    # 100%.  Normalize only for the closed stacks drawn in the figure while
    # retaining the unnormalized values in the result CSV.
    display_shares: Dict[str, Dict[str, float]] = {
        metric: {} for _, metric in STAGES
    }
    for _, metric in STAGES:
        raw_sum = sum(raw_share_medians[metric].values())
        for component in COMPONENTS:
            display_shares[metric][component] = (
                raw_share_medians[metric][component] / raw_sum * 100.0
            )

    stage_medians = {
        metric: median(stage_totals[metric]) for _, metric in STAGES
    }
    rows: list[dict[str, float | str]] = []
    for component in COMPONENTS:
        row: dict[str, float | str] = {"component": component}
        for stage_label, metric in STAGES:
            key = stage_label.lower()
            share = display_shares[metric][component]
            row[f"{key}_component_marginal_median_tco2e"] = (
                marginal_component_medians[metric][component]
            )
            row[f"{key}_raw_median_within_stage_share_percent"] = (
                raw_share_medians[metric][component]
            )
            row[f"{key}_display_share_percent"] = share
            row[f"{key}_display_segment_tco2e"] = (
                stage_medians[metric] * share / 100.0
            )
        rows.append(row)

    totals = {
        "manufacturing_stage_p5_tco2e": percentile(
            manufacturing_totals,
            5,
        ),
        "manufacturing_stage_median_tco2e": stage_medians[
            "manufacturing_tco2e"
        ],
        "manufacturing_stage_p95_tco2e": percentile(
            manufacturing_totals,
            95,
        ),
        "launch_stage_p5_tco2e": percentile(
            launch_totals,
            5,
        ),
        "launch_stage_median_tco2e": stage_medians["launch_tco2e"],
        "launch_stage_p95_tco2e": percentile(
            launch_totals,
            95,
        ),
        "joint_total_median_tco2e": median(joint_totals),
        "manufacturing_median_overall_share_percent": (
            manufacturing_overall_share
        ),
        "launch_median_overall_share_percent": (
            100.0 - manufacturing_overall_share
        ),
    }
    return rows, totals


def write_csv(
    rows: Sequence[Mapping[str, float | str]],
    totals: Mapping[str, float],
) -> Path:
    OUT_DATA.mkdir(parents=True, exist_ok=True)
    path = OUT_DATA / "spacecarbon_manufacturing_launch_breakdown.csv"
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

    totals_path = (
        OUT_DATA / "spacecarbon_manufacturing_launch_breakdown_totals.csv"
    )
    with totals_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(("metric", "value"))
        for key, value in totals.items():
            writer.writerow((key, f"{value:.9f}"))
    return path


def plot(
    rows: Sequence[Mapping[str, float | str]],
    totals: Mapping[str, float],
) -> Dict[str, Path]:
    OUT_FIG.mkdir(parents=True, exist_ok=True)
    matplotlib.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
            "font.size": 8.0,
            "axes.labelsize": 9.0,
            "xtick.labelsize": 8.5,
            "ytick.labelsize": 8.0,
            "legend.fontsize": 7.6,
            "figure.dpi": 300,
            "savefig.dpi": 300,
            "savefig.bbox": "tight",
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "hatch.linewidth": 0.65,
        }
    )

    row_by_component = {
        str(row["component"]): row for row in rows
    }
    stage_specs = (
        (
            "Manufacturing",
            "manufacturing_display_segment_tco2e",
            "manufacturing_display_share_percent",
            "manufacturing_stage_median_tco2e",
            "manufacturing_median_overall_share_percent",
        ),
        (
            "Launch",
            "launch_display_segment_tco2e",
            "launch_display_share_percent",
            "launch_stage_median_tco2e",
            "launch_median_overall_share_percent",
        ),
    )
    x = np.arange(len(stage_specs), dtype=float)

    fig, ax = plt.subplots(figsize=(3.35, 3.02))
    bottoms = np.zeros(len(stage_specs), dtype=float)

    for component in COMPONENTS:
        heights = np.array(
            [
                float(row_by_component[component][stage[1]])
                for stage in stage_specs
            ]
        )
        style = STYLES[component]
        bars = ax.bar(
            x,
            heights,
            width=0.56,
            bottom=bottoms,
            facecolor=style["facecolor"],
            edgecolor="#111111",
            linewidth=0.65,
            hatch=style["hatch"],
            zorder=3,
        )

        for stage_index, bar in enumerate(bars):
            share = float(
                row_by_component[component][stage_specs[stage_index][2]]
            )
            ax.text(
                bar.get_x() + bar.get_width() / 2.0,
                bottoms[stage_index] + heights[stage_index] / 2.0,
                f"{share:.2f}%",
                ha="center",
                va="center",
                color=str(style["textcolor"]),
                fontsize=7.0,
                fontweight="normal",
                zorder=4,
            )
        bottoms += heights

    maximum = max(bottoms)
    for stage_index, stage in enumerate(stage_specs):
        stage_total = totals[stage[3]]
        overall_share = totals[stage[4]]
        ax.text(
            x[stage_index],
            bottoms[stage_index] + maximum * 0.032,
            (
                f"{stage_total:.2f} tCO$_2$\n"
                f"({overall_share:.1f}% of M+L)"
            ),
            ha="center",
            va="bottom",
            fontsize=7.6,
            linespacing=0.95,
            zorder=4,
        )

    legend_handles_by_component = {
        component: Patch(
            facecolor=STYLES[component]["facecolor"],
            edgecolor="#111111",
            linewidth=0.65,
            hatch=STYLES[component]["hatch"],
            label=DISPLAY_LABELS[component],
        )
        for component in COMPONENTS
    }
    # Matplotlib fills multi-column legends column by column.  This input
    # order yields the visual row order used by the bottom-to-top stack:
    # Solar, Computing, Cooling / Battery, Bus + comm.
    legend_order = (
        "Solar array",
        "Battery",
        "Computing HW",
        "Bus+comm.",
        "Cooling",
    )
    legend = ax.legend(
        handles=[
            legend_handles_by_component[component]
            for component in legend_order
        ],
        loc="lower center",
        bbox_to_anchor=(0.5, 1.055),
        ncol=3,
        frameon=True,
        fancybox=False,
        framealpha=1.0,
        facecolor="#FFFFFF",
        edgecolor="#555555",
        handlelength=1.25,
        handleheight=1.0,
        borderpad=0.35,
        columnspacing=0.75,
        labelspacing=0.25,
    )
    legend.get_frame().set_linewidth(0.6)

    ax.set_xticks(x)
    ax.set_xticklabels([stage[0] for stage in stage_specs])
    ax.set_ylabel("Carbon (tCO$_2$)")
    ax.set_xlim(-0.55, 1.55)
    ax.set_ylim(0, maximum * 1.24)
    ax.yaxis.set_major_locator(MultipleLocator(2.0))
    ax.yaxis.set_minor_locator(MultipleLocator(1.0))
    ax.grid(False)
    for spine in ax.spines.values():
        spine.set_visible(True)
        spine.set_color("#111111")
        spine.set_linewidth(0.8)
    ax.tick_params(axis="both", width=0.75, length=3)
    ax.tick_params(axis="y", which="minor", width=0.6, length=1.8)
    fig.subplots_adjust(
        left=0.18,
        right=0.985,
        top=0.75,
        bottom=0.15,
    )

    stem = OUT_FIG / "spacecarbon_manufacturing_launch_breakdown"
    paths: Dict[str, Path] = {}
    for extension in ("pdf", "png", "svg"):
        path = stem.with_suffix(f".{extension}")
        fig.savefig(path, dpi=300, pad_inches=0.02)
        paths[extension] = path
    plt.close(fig)
    return paths


def write_metadata(
    csv_path: Path,
    figure_paths: Mapping[str, Path],
    totals: Mapping[str, float],
) -> Path:
    metadata = {
        "model": "OrbitalCarbon",
        "sample_count": SAMPLE_COUNT,
        "base_seed": BASE_SEED,
        "scope": ["manufacturing", "launch"],
        "input": (
            "The OrbitalCarbon KDE path and inputs recorded in "
            "data/evaluation_table7/table7_empirical_kde_metadata.json"
        ),
        "result_csv": str(csv_path.relative_to(ROOT)),
        "totals_csv": (
            "data/evaluation_table7/"
            "spacecarbon_manufacturing_launch_breakdown_totals.csv"
        ),
        "figures": {
            extension: str(path.relative_to(ROOT))
            for extension, path in figure_paths.items()
        },
        "calculation": (
            "For each OrbitalCarbon realization, components are first summed "
            "within manufacturing and launch. Bar heights are medians of "
            "those stage totals. Overall shares are medians of the "
            "realization-wise manufacturing/(manufacturing+launch) and "
            "launch/(manufacturing+launch) ratios. Within-stage component "
            "shares are medians of realization-wise component/stage ratios; "
            "those five medians are normalized to 100% only to close each "
            "displayed stack."
        ),
        "manufacturing_stage_median_tco2e": totals[
            "manufacturing_stage_median_tco2e"
        ],
        "manufacturing_stage_p5_tco2e": totals[
            "manufacturing_stage_p5_tco2e"
        ],
        "manufacturing_stage_p95_tco2e": totals[
            "manufacturing_stage_p95_tco2e"
        ],
        "launch_stage_median_tco2e": totals[
            "launch_stage_median_tco2e"
        ],
        "launch_stage_p5_tco2e": totals[
            "launch_stage_p5_tco2e"
        ],
        "launch_stage_p95_tco2e": totals[
            "launch_stage_p95_tco2e"
        ],
        "joint_total_median_tco2e": totals[
            "joint_total_median_tco2e"
        ],
        "manufacturing_median_overall_share_percent": totals[
            "manufacturing_median_overall_share_percent"
        ],
        "launch_median_overall_share_percent": totals[
            "launch_median_overall_share_percent"
        ],
        "caption_claim": (
            "Launch contributes the larger typical share of OrbitalCarbon's "
            "manufacturing-plus-launch footprint. Solar dominates "
            "manufacturing, whereas cooling and bus/communication are the "
            "largest launch allocations."
        ),
        "caption_note": (
            "Bars show median manufacturing and launch totals. Segment "
            "labels show normalized medians of "
            "realization-wise component shares within each stage, and the "
            "percentages above the bars show median stage shares of the "
            "manufacturing-plus-launch total."
        ),
        "limitations": [
            "Component-wise medians of compositional shares need not sum "
            "exactly to 100%, so the within-stage median shares are "
            "normalized only for the closed visual stacks; both raw and "
            "normalized values are retained in the result CSV.",
            "The ratio of the two median bar heights can differ slightly "
            "from the median realization-wise overall shares printed above "
            "the bars.",
        ],
    }
    path = (
        OUT_DATA
        / "spacecarbon_manufacturing_launch_breakdown_metadata.json"
    )
    path.write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return path


def main() -> None:
    rows, totals = compute_breakdown()
    csv_path = write_csv(rows, totals)
    figure_paths = plot(rows, totals)
    metadata_path = write_metadata(csv_path, figure_paths, totals)

    print(f"Wrote {csv_path}")
    print(
        "Wrote "
        + str(
            OUT_DATA
            / "spacecarbon_manufacturing_launch_breakdown_totals.csv"
        )
    )
    print(f"Wrote {metadata_path}")
    for path in figure_paths.values():
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
