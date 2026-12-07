#!/usr/bin/env python3
"""Plot manufacturing and launch shares for each modeled component.

The figure uses the same 50,000 paired empirical/KDE draws as Table 7.  For
each realization and component, it computes

    manufacturing_share = manufacturing / (manufacturing + launch)

before summarizing the share distribution.
"""

from __future__ import annotations

import csv
import json
import statistics
from pathlib import Path
from typing import Dict, List, Mapping, Sequence

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Patch

from compute_table7_empirical_kde import (
    BASE_SEED,
    FULL_UTILIZATION_LAUNCH_T,
    SAMPLE_COUNT,
    build_draw_sequences,
    computing_hardware_kg,
    load_empirical_inputs,
    percentile,
)


ROOT = Path(__file__).resolve().parents[1]
OUT_DATA = ROOT / "data" / "evaluation_table7"
OUT_FIG = ROOT / "Figures"
TABLE7_RESULTS = OUT_DATA / "table7_empirical_kde_results.csv"

COMPONENTS = (
    "Solar array",
    "Computing HW",
    "Cooling",
    "Battery",
    "Bus+comm.",
)

DISPLAY_LABELS = {
    "Solar array": "Solar array",
    "Computing HW": "Computing HW",
    "Cooling": "Cooling",
    "Battery": "Battery",
    "Bus+comm.": "Bus + comm.",
}

SOURCE_LABELS = {
    "Ground truth": "Ground truth (empirical)",
    "OrbitalCarbon": "OrbitalCarbon (KDE)",
}

MANUFACTURING_COLOR = "#0077BB"
LAUNCH_COLOR = "#EE7733"


def stage_samples(
    draws: Mapping[str, Sequence[float]],
    empirical: Mapping[str, Sequence[float]],
) -> Dict[str, Dict[str, List[float]]]:
    samples = {
        component: {
            "manufacturing_tco2e": [],
            "launch_tco2e": [],
            "total_tco2e": [],
            "manufacturing_share_percent": [],
            "launch_share_percent": [],
        }
        for component in COMPONENTS
    }

    nand_reference_ci = percentile(empirical["nand_ci"], 50)
    solar_reference_ci = statistics.fmean(empirical["solar_ci"])

    for index in range(SAMPLE_COUNT):
        computing_draw = {
            "gpu_ci": draws["gpu_ci"][index],
            "cpu_ci": draws["cpu_ci"][index],
            "hbm3_ci": draws["hbm3_ci"][index],
            "dram_ci": draws["dram_ci"][index],
            "nand_ci": draws["nand_ci"][index],
            "eps_5nm": draws["eps_5nm"][index],
            "yield_5nm": draws["yield_5nm"][index],
            "eps_10nm": draws["eps_10nm"][index],
            "yield_10nm": draws["yield_10nm"][index],
        }
        manufacturing = {
            "Solar array": 3.25
            * (
                (1.0 - 0.407)
                + 0.407
                * draws["solar_ci"][index]
                / solar_reference_ci
            ),
            "Computing HW": (
                computing_hardware_kg(
                    computing_draw,
                    nand_reference_ci,
                )
                / 1000.0
            ),
            "Cooling": 2.29,
            "Battery": 0.63,
            "Bus+comm.": 1.63,
        }
        utilization = draws["payload_utilization"][index]

        for component in COMPONENTS:
            launch = (
                FULL_UTILIZATION_LAUNCH_T[component] / utilization
            )
            total = manufacturing[component] + launch
            manufacturing_share = manufacturing[component] / total * 100.0
            launch_share = 100.0 - manufacturing_share

            samples[component]["manufacturing_tco2e"].append(
                manufacturing[component]
            )
            samples[component]["launch_tco2e"].append(launch)
            samples[component]["total_tco2e"].append(total)
            samples[component]["manufacturing_share_percent"].append(
                manufacturing_share
            )
            samples[component]["launch_share_percent"].append(launch_share)

    return samples


def summarize(
    source: str,
    samples: Mapping[str, Mapping[str, Sequence[float]]],
) -> List[Dict[str, float | str]]:
    rows: List[Dict[str, float | str]] = []
    for component in COMPONENTS:
        values = samples[component]
        manufacturing_share_median = percentile(
            values["manufacturing_share_percent"],
            50,
        )
        launch_share_median = 100.0 - manufacturing_share_median
        rows.append(
            {
                "source": source,
                "component": component,
                "manufacturing_median_tco2e": percentile(
                    values["manufacturing_tco2e"],
                    50,
                ),
                "launch_median_tco2e": percentile(
                    values["launch_tco2e"],
                    50,
                ),
                "total_median_tco2e": percentile(
                    values["total_tco2e"],
                    50,
                ),
                "manufacturing_share_p5_percent": percentile(
                    values["manufacturing_share_percent"],
                    5,
                ),
                "manufacturing_share_median_percent": (
                    manufacturing_share_median
                ),
                "manufacturing_share_p95_percent": percentile(
                    values["manufacturing_share_percent"],
                    95,
                ),
                "launch_share_p5_percent": percentile(
                    values["launch_share_percent"],
                    5,
                ),
                "launch_share_median_percent": launch_share_median,
                "launch_share_p95_percent": percentile(
                    values["launch_share_percent"],
                    95,
                ),
            }
        )
    return rows


def verify_total_medians(rows: Sequence[Mapping[str, float | str]]) -> None:
    expected: Dict[tuple[str, str], float] = {}
    with TABLE7_RESULTS.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if (
                row["source"] in SOURCE_LABELS
                and row["metric"] == "tCO2e"
                and row["component"] in COMPONENTS
            ):
                expected[(row["source"], row["component"])] = float(
                    row["p50"]
                )

    for row in rows:
        key = (str(row["source"]), str(row["component"]))
        difference = abs(
            float(row["total_median_tco2e"]) - expected[key]
        )
        if difference > 5e-9:
            raise AssertionError(
                f"Table 7 median mismatch for {key}: {difference}"
            )


def write_csv(rows: Sequence[Mapping[str, float | str]]) -> Path:
    OUT_DATA.mkdir(parents=True, exist_ok=True)
    path = OUT_DATA / "component_manufacturing_launch_shares.csv"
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


def draw_panel(
    ax: plt.Axes,
    rows: Sequence[Mapping[str, float | str]],
    source: str,
    *,
    show_y_labels: bool,
) -> None:
    source_rows = {
        str(row["component"]): row
        for row in rows
        if row["source"] == source
    }
    y = np.arange(len(COMPONENTS))
    manufacturing = np.array(
        [
            float(
                source_rows[component][
                    "manufacturing_share_median_percent"
                ]
            )
            for component in COMPONENTS
        ]
    )
    launch = 100.0 - manufacturing

    ax.barh(
        y,
        manufacturing,
        height=0.62,
        color=MANUFACTURING_COLOR,
        edgecolor="#111111",
        linewidth=0.45,
    )
    ax.barh(
        y,
        launch,
        left=manufacturing,
        height=0.62,
        color=LAUNCH_COLOR,
        edgecolor="#111111",
        linewidth=0.45,
        hatch="////",
    )

    for index, component in enumerate(COMPONENTS):
        row = source_rows[component]
        manufacturing_value = float(row["manufacturing_median_tco2e"])
        launch_value = float(row["launch_median_tco2e"])
        ax.text(
            manufacturing[index] / 2.0,
            index,
            f"{manufacturing[index]:.0f}%\n{manufacturing_value:.2f}",
            ha="center",
            va="center",
            color="white",
            fontsize=7.2,
            linespacing=0.9,
        )
        ax.text(
            manufacturing[index] + launch[index] / 2.0,
            index,
            f"{launch[index]:.0f}%\n{launch_value:.2f}",
            ha="center",
            va="center",
            color="#111111",
            fontsize=7.2,
            linespacing=0.9,
        )

    ax.set_title(SOURCE_LABELS[source], fontsize=9.2, pad=5)
    ax.set_xlim(0, 100)
    ax.set_xticks(np.arange(0, 101, 20))
    ax.set_yticks(y)
    ax.set_yticklabels(
        [DISPLAY_LABELS[component] for component in COMPONENTS]
    )
    if not show_y_labels:
        ax.tick_params(axis="y", labelleft=False)
    ax.grid(
        axis="x",
        color="#C8C8C8",
        linewidth=0.45,
        linestyle=(0, (2, 2)),
    )
    ax.set_axisbelow(True)
    ax.tick_params(axis="both", length=0)
    for spine in ("top", "right", "left"):
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set_color("#555555")
    ax.spines["bottom"].set_linewidth(0.6)


def plot(rows: Sequence[Mapping[str, float | str]]) -> Dict[str, Path]:
    OUT_FIG.mkdir(parents=True, exist_ok=True)
    matplotlib.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
            "font.size": 8,
            "axes.labelsize": 9,
            "xtick.labelsize": 7.5,
            "ytick.labelsize": 8,
            "legend.fontsize": 8,
            "figure.dpi": 300,
            "savefig.dpi": 300,
            "savefig.bbox": "tight",
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "hatch.linewidth": 0.6,
        }
    )

    fig, axes = plt.subplots(
        1,
        2,
        figsize=(7.15, 3.0),
        sharey=True,
    )
    draw_panel(
        axes[0],
        rows,
        "Ground truth",
        show_y_labels=True,
    )
    draw_panel(
        axes[1],
        rows,
        "OrbitalCarbon",
        show_y_labels=False,
    )
    axes[0].invert_yaxis()

    fig.supxlabel(
        "Share of manufacturing-plus-launch carbon (%)",
        fontsize=9,
        y=0.04,
    )
    fig.legend(
        handles=[
            Patch(
                facecolor=MANUFACTURING_COLOR,
                edgecolor="#111111",
                linewidth=0.45,
                label="Manufacturing",
            ),
            Patch(
                facecolor=LAUNCH_COLOR,
                edgecolor="#111111",
                linewidth=0.45,
                hatch="////",
                label="Launch",
            ),
        ],
        loc="upper center",
        bbox_to_anchor=(0.5, 1.01),
        ncol=2,
        frameon=False,
        handlelength=1.8,
        columnspacing=1.8,
    )
    fig.subplots_adjust(
        left=0.165,
        right=0.995,
        top=0.82,
        bottom=0.19,
        wspace=0.08,
    )

    stem = OUT_FIG / "component_manufacturing_launch_share"
    paths: Dict[str, Path] = {}
    for extension in ("pdf", "png", "svg"):
        path = stem.with_suffix(f".{extension}")
        fig.savefig(path, dpi=300)
        paths[extension] = path
    plt.close(fig)
    return paths


def write_metadata(
    csv_path: Path,
    figure_paths: Mapping[str, Path],
) -> Path:
    metadata = {
        "sample_count_per_path": SAMPLE_COUNT,
        "base_seed": BASE_SEED,
        "scope": ["manufacturing", "launch"],
        "share_definition": (
            "For each realization and component, stage carbon is divided by "
            "that realization's manufacturing-plus-launch total; bars show "
            "the median of the resulting share distribution."
        ),
        "segment_value_definition": (
            "Numbers below percentages inside the bars are the marginal "
            "median stage emissions in tCO2e."
        ),
        "source_data": [
            "data/evaluation_table7/table7_empirical_kde_results.csv",
            "the empirical input datasets and KDE grids recorded in "
            "data/evaluation_table7/table7_empirical_kde_metadata.json",
        ],
        "result_csv": str(csv_path.relative_to(ROOT)),
        "figures": {
            extension: str(path.relative_to(ROOT))
            for extension, path in figure_paths.items()
        },
        "caption_claim": (
            "Launch dominates the median manufacturing-plus-launch footprint "
            "for computing hardware, cooling, battery, and bus/communication, "
            "while manufacturing dominates the solar-array footprint; the KDE "
            "path preserves the empirical composition pattern."
        ),
        "limitations": [
            "Ground truth is an empirical-input accounting benchmark, not a "
            "direct measurement of component emissions.",
            "Bars report median per-realization shares; values printed inside "
            "segments are marginal stage medians and need not sum exactly to "
            "the median of the joint total.",
        ],
    }
    path = OUT_DATA / "component_manufacturing_launch_share_metadata.json"
    path.write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return path


def main() -> None:
    empirical = load_empirical_inputs()
    empirical_draws, kde_draws, _ = build_draw_sequences(empirical)
    rows = [
        *summarize(
            "Ground truth",
            stage_samples(empirical_draws, empirical),
        ),
        *summarize(
            "OrbitalCarbon",
            stage_samples(kde_draws, empirical),
        ),
    ]
    verify_total_medians(rows)
    csv_path = write_csv(rows)
    figure_paths = plot(rows)
    metadata_path = write_metadata(csv_path, figure_paths)

    print(f"Wrote {csv_path}")
    print(f"Wrote {metadata_path}")
    for path in figure_paths.values():
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
