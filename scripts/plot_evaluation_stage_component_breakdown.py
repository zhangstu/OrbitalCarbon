#!/usr/bin/env python3
"""Plot the OrbitalCarbon median component breakdown for each lifecycle stage.

The values are read directly from the component-level evaluation table.  Each
bar is a lifecycle stage and each stacked segment is one of the five top-level
components reported in that table.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Dict

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Patch
from matplotlib.ticker import MultipleLocator


ROOT = Path(__file__).resolve().parents[1]
INPUT = (
    ROOT
    / "data"
    / "evaluation_table3"
    / "table3_component_percentile_values.csv"
)
OUTPUT_DIR = ROOT / "Figures"
OUTPUT_STEM = OUTPUT_DIR / "evaluation_stage_component_breakdown"

STAGES = (
    ("Manu.", "Manufacture"),
    ("Launch", "Launch"),
    ("Re-ent.", "Re-entry"),
)

# Preserve the component order used in the evaluation table.
COMPONENTS = (
    "Solar array",
    "Battery",
    "Radiative cooling",
    "Computing system",
    "Satellite bus and communication",
)

DISPLAY_LABELS = {
    "Solar array": "Solar array",
    "Battery": "Battery",
    "Radiative cooling": "Radiative cooling",
    "Computing system": "Computing system",
    "Satellite bus and communication": "Bus + comm.",
}

# Grayscale and hatching follow the visual language of the LLMSpace example
# while remaining distinguishable when printed without color.
STYLES = {
    "Solar array": {"facecolor": "#BDBDBD", "hatch": None},
    "Battery": {"facecolor": "#4D4D4D", "hatch": None},
    "Radiative cooling": {"facecolor": "#FFFFFF", "hatch": "///"},
    "Computing system": {"facecolor": "#888888", "hatch": None},
    "Satellite bus and communication": {
        "facecolor": "#FFFFFF",
        "hatch": None,
    },
}


def read_medians() -> Dict[str, Dict[str, float]]:
    """Read the OrbitalCarbon median for every stage/component pair."""
    if not INPUT.exists():
        raise FileNotFoundError(
            f"Missing {INPUT}. Run scripts/compute_evaluation_table.py first."
        )

    values: Dict[str, Dict[str, float]] = {
        stage_key: {} for stage_key, _ in STAGES
    }
    with INPUT.open(newline="") as source:
        for row in csv.DictReader(source):
            component = row["component"]
            stage = row["carbon_item"]
            if component in COMPONENTS and stage in values:
                values[stage][component] = float(
                    row["spacecarbon_median_tco2e"]
                )

    missing = [
        f"{stage}/{component}"
        for stage, _ in STAGES
        for component in COMPONENTS
        if component not in values[stage]
    ]
    if missing:
        raise ValueError(f"Missing evaluation-table values: {', '.join(missing)}")
    return values


def plot(values: Dict[str, Dict[str, float]]) -> None:
    """Create PDF, SVG, and PNG versions of the stacked-bar figure."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    with plt.rc_context(
        {
            "font.family": "DejaVu Sans",
            "font.size": 7.2,
            "axes.labelsize": 8.0,
            "xtick.labelsize": 7.5,
            "ytick.labelsize": 7.0,
            "hatch.linewidth": 0.8,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
        }
    ):
        fig, ax = plt.subplots(figsize=(3.35, 3.05), constrained_layout=True)

        x_positions = np.arange(len(STAGES), dtype=float)
        bottoms = np.zeros(len(STAGES), dtype=float)
        for component in COMPONENTS:
            heights = np.array(
                [values[stage][component] for stage, _ in STAGES],
                dtype=float,
            )
            style = STYLES[component]
            ax.bar(
                x_positions,
                heights,
                bottom=bottoms,
                width=0.58,
                facecolor=style["facecolor"],
                edgecolor="#111111",
                linewidth=0.75,
                hatch=style["hatch"],
                zorder=3,
            )
            bottoms += heights

        ax.set_xticks(x_positions, [label for _, label in STAGES])
        ax.set_ylabel(r"Embodied carbon (tCO$_2$e)")
        ax.set_ylim(0, 100)
        ax.yaxis.set_major_locator(MultipleLocator(20))
        ax.yaxis.set_minor_locator(MultipleLocator(10))
        ax.grid(axis="y", which="major", color="#8A8A8A", linewidth=0.45)
        ax.grid(
            axis="y",
            which="minor",
            color="#C8C8C8",
            linewidth=0.35,
            linestyle=":",
        )
        ax.set_axisbelow(True)

        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_linewidth(0.8)
        ax.spines["bottom"].set_linewidth(0.8)
        ax.tick_params(direction="out", width=0.8, length=3.0)
        ax.tick_params(which="minor", width=0.7, length=1.8)

        legend_handles = [
            Patch(
                facecolor=STYLES[component]["facecolor"],
                edgecolor="#111111",
                linewidth=0.75,
                hatch=STYLES[component]["hatch"],
                label=DISPLAY_LABELS[component],
            )
            for component in COMPONENTS
        ]
        ax.legend(
            handles=legend_handles,
            loc="lower center",
            bbox_to_anchor=(0.5, 1.01),
            ncol=2,
            frameon=True,
            fancybox=False,
            framealpha=1.0,
            facecolor="#FFFFFF",
            edgecolor="#111111",
            fontsize=6.4,
            handlelength=1.3,
            handleheight=1.15,
            columnspacing=1.1,
            labelspacing=0.35,
            borderpad=0.4,
        )

        for extension in ("pdf", "svg", "png"):
            fig.savefig(
                OUTPUT_STEM.with_suffix(f".{extension}"),
                dpi=400,
                bbox_inches="tight",
                pad_inches=0.02,
            )
        plt.close(fig)


def main() -> None:
    values = read_medians()
    plot(values)
    totals = {
        label: sum(values[stage].values()) for stage, label in STAGES
    }
    print(
        "Stage totals (tCO2e): "
        + ", ".join(f"{stage}={total:.2f}" for stage, total in totals.items())
    )
    print(f"Wrote {OUTPUT_STEM}.pdf/.svg/.png")


if __name__ == "__main__":
    main()
