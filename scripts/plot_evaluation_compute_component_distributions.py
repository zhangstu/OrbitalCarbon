#!/usr/bin/env python3
"""Plot component-level compute-carbon distributions for Evaluation.

The plots show OrbitalCarbon Monte Carlo outputs for GPU, CPU, memory, and
storage manufacturing carbon. Since LLMSpace, NE, and DirtyBits do not provide
separable GPU/CPU/memory/storage values in the comparison frame, their markers
are proportional allocations of each deterministic computing-hardware total
using the OrbitalCarbon component median shares.
"""

from __future__ import annotations

import csv
import random
from pathlib import Path
from typing import Dict, List, Mapping, Sequence, Tuple

import matplotlib.pyplot as plt
import numpy as np

from compute_evaluation_table import (
    DATA,
    ROOT,
    SAMPLE_COUNT,
    SEED,
    kg_to_t,
    median,
    percentile,
    read_ci_samples,
    read_hourly_lifecycle_ci_samples,
    read_kde_grid,
)


OUT_DATA = ROOT / "data" / "evaluation_table3"
OUT_FIG = ROOT / "Figures"

COMPONENTS = ("GPU", "CPU", "Memory", "Storage")
PERCENTILES = (5, 10, 50, 90, 95)

# Evaluation hardware configuration from AnonymousSubmission2027.tex.
GPU_COUNT = 8
H100_DIE_AREA_CM2 = 8.14
CPU_COUNT = 2

# Intel Xeon 8480C is treated as an Intel-7/Sapphire-Rapids-class CPU. Public
# package-level die-area reporting is not as clean as H100; this effective logic
# area keeps CPU carbon explicit without absorbing it into the residual term.
CPU_EFFECTIVE_DIE_AREA_CM2 = 16.0

HBM3_CAPACITY_GB = 640.0
SYSTEM_DRAM_CAPACITY_GB = 2048.0
SSD_CAPACITY_GB = 30720.0

BASELINE_TOTAL_TCO2E = {
    "LLMSpace": 0.960000000,
    "NE": 3583.0 * 271.0 / 1_000_000.0,
    "DirtyBits": (
        GPU_COUNT * H100_DIE_AREA_CM2 * 0.250
        + CPU_COUNT * CPU_EFFECTIVE_DIE_AREA_CM2 * 0.250
        + (HBM3_CAPACITY_GB + SYSTEM_DRAM_CAPACITY_GB)
        * (3.0 * 365.0 * 24.0 * 3600.0 * 5.0 * 1e-9)
        + SSD_CAPACITY_GB * 0.160
    )
    / 1000.0,
}

# Processor process-gas and material emissions from the appendix table.
GPS_MPS_BY_NODE = {
    "5nm": (225.0, 500.0),
    "10nm": (150.0, 500.0),
}

# Memory and storage constants follow the evaluation/table appendix.
HBM3_EPS_OVER_BD_KWH_PER_GB = 0.075
HBM3_NON_ELECTRIC_KGCO2E_PER_GB = 0.20872
DDR4_ELECTRIC_CARBON_GCO2E_PER_GB_AT_REF_CI = 35.74
DDR4_TOTAL_CARBON_GCO2E_PER_GB = 65.0
DDR4_REF_CI_GCO2E_PER_KWH = 417.06
DDR4_EPS_KWH_PER_GB = (
    DDR4_ELECTRIC_CARBON_GCO2E_PER_GB_AT_REF_CI / DDR4_REF_CI_GCO2E_PER_KWH
)
DDR4_NON_ELECTRIC_KGCO2E_PER_GB = (
    DDR4_TOTAL_CARBON_GCO2E_PER_GB
    - DDR4_ELECTRIC_CARBON_GCO2E_PER_GB_AT_REF_CI
) / 1000.0
NYTRO_3530_SSD_EMBODIED_CARBON_GCO2E_PER_GB = 6.27
NYTRO_3530_SSD_ENERGY_CARBON_REF_GCO2E_PER_GB = 4.25
NYTRO_3530_SSD_OTHER_CARBON_GCO2E_PER_GB = 2.02


def processor_kg(
    count: int,
    die_area_cm2: float,
    ci_gco2e_per_kwh: float,
    eps_kwh_per_cm2: float,
    yield_value: float,
    node: str,
) -> float:
    gps, mps = GPS_MPS_BY_NODE[node]
    return (
        count
        * die_area_cm2
        / yield_value
        * (ci_gco2e_per_kwh * eps_kwh_per_cm2 / 1000.0 + (gps + mps) / 1000.0)
    )


def memory_kg(
    hbm3_ci_gco2e_per_kwh: float,
    dram_ci_gco2e_per_kwh: float,
) -> float:
    hbm3 = HBM3_CAPACITY_GB * (
        hbm3_ci_gco2e_per_kwh * HBM3_EPS_OVER_BD_KWH_PER_GB / 1000.0
        + HBM3_NON_ELECTRIC_KGCO2E_PER_GB
    )
    system_dram = SYSTEM_DRAM_CAPACITY_GB * (
        dram_ci_gco2e_per_kwh * DDR4_EPS_KWH_PER_GB / 1000.0
        + DDR4_NON_ELECTRIC_KGCO2E_PER_GB
    )
    return hbm3 + system_dram


def storage_kg(
    nand_ci_gco2e_per_kwh: float,
    median_nand_ci_gco2e_per_kwh: float,
) -> float:
    return (
        SSD_CAPACITY_GB
        * (
            NYTRO_3530_SSD_ENERGY_CARBON_REF_GCO2E_PER_GB
            * nand_ci_gco2e_per_kwh
            / median_nand_ci_gco2e_per_kwh
            + NYTRO_3530_SSD_OTHER_CARBON_GCO2E_PER_GB
        )
        / 1000.0
    )


def sample_components() -> Dict[str, List[float]]:
    rng = random.Random(SEED)

    memstor_ci = read_ci_samples(
        DATA / "memory_storage_manufacturing_ci_samples_2024_2025.csv",
        "technology",
    )
    eps_5nm_x, eps_5nm_w = read_kde_grid(DATA / "eps_kde_figure2_style.csv", "5nm")
    yield_5nm_x, yield_5nm_w = read_kde_grid(
        DATA / "yield_kde_figure2_style.csv", "5nm"
    )
    eps_10nm_x, eps_10nm_w = read_kde_grid(
        DATA / "eps_kde_figure2_style.csv", "10nm"
    )
    yield_10nm_x, yield_10nm_w = read_kde_grid(
        DATA / "yield_kde_figure2_style.csv", "10nm"
    )

    gpu_ci, _ = read_hourly_lifecycle_ci_samples("TW")
    hbm3_ci, _ = read_hourly_lifecycle_ci_samples("KR")
    cpu_us_ci, _ = read_hourly_lifecycle_ci_samples("US")
    cpu_ie_ci, _ = read_hourly_lifecycle_ci_samples("IE")
    cpu_logic_ci = cpu_us_ci + cpu_ie_ci
    dram_ci = memstor_ci["Memory(DRAM)"]
    nand_ci = memstor_ci["Storage(NAND)"]
    med_nand_ci = median(nand_ci)

    samples = {component: [] for component in COMPONENTS}
    for _ in range(SAMPLE_COUNT):
        samples["GPU"].append(
            kg_to_t(
                processor_kg(
                    GPU_COUNT,
                    H100_DIE_AREA_CM2,
                    rng.choice(gpu_ci),
                    rng.choices(eps_5nm_x, weights=eps_5nm_w, k=1)[0],
                    rng.choices(yield_5nm_x, weights=yield_5nm_w, k=1)[0],
                    "5nm",
                )
            )
        )
        samples["CPU"].append(
            kg_to_t(
                processor_kg(
                    CPU_COUNT,
                    CPU_EFFECTIVE_DIE_AREA_CM2,
                    rng.choice(cpu_logic_ci),
                    rng.choices(eps_10nm_x, weights=eps_10nm_w, k=1)[0],
                    rng.choices(yield_10nm_x, weights=yield_10nm_w, k=1)[0],
                    "10nm",
                )
            )
        )
        samples["Memory"].append(
            kg_to_t(memory_kg(rng.choice(hbm3_ci), rng.choice(dram_ci)))
        )
        samples["Storage"].append(kg_to_t(storage_kg(rng.choice(nand_ci), med_nand_ci)))
    return samples


def kde_line(values: Sequence[float]) -> Tuple[np.ndarray, np.ndarray]:
    arr = np.asarray(values, dtype=float)
    xmin = float(arr.min())
    xmax = float(arr.max())
    spread = xmax - xmin
    padding = max(spread * 0.20, 0.005)
    xs = np.linspace(max(0.0, xmin - padding), xmax + padding, 500)
    std = float(arr.std(ddof=1))
    bandwidth = 1.06 * std * (len(arr) ** (-1.0 / 5.0))
    if bandwidth <= 0:
        bandwidth = max(spread / 30.0, 0.001)
    diff = (xs[:, None] - arr[None, :]) / bandwidth
    density = np.exp(-0.5 * diff * diff).mean(axis=1) / (
        bandwidth * np.sqrt(2.0 * np.pi)
    )
    return xs, density


def component_percentiles(values: Sequence[float]) -> Dict[int, float]:
    return {p: percentile(values, p) for p in PERCENTILES}


def baseline_allocations(
    samples: Mapping[str, Sequence[float]]
) -> Dict[str, Dict[str, float]]:
    medians = {component: median(values) for component, values in samples.items()}
    median_total = sum(medians.values())
    shares = {component: medians[component] / median_total for component in COMPONENTS}
    return {
        baseline: {
            component: total_tco2e * shares[component]
            for component in COMPONENTS
        }
        for baseline, total_tco2e in BASELINE_TOTAL_TCO2E.items()
    }


def write_summary(
    samples: Mapping[str, Sequence[float]],
    baselines: Mapping[str, Mapping[str, float]],
) -> None:
    OUT_DATA.mkdir(parents=True, exist_ok=True)
    summary_path = OUT_DATA / "compute_component_distribution_summary.csv"
    with summary_path.open("w", newline="") as f:
        fieldnames = [
            "component",
            "spacecarbon_p5_tco2e",
            "spacecarbon_p10_tco2e",
            "spacecarbon_p50_tco2e",
            "spacecarbon_p90_tco2e",
            "spacecarbon_p95_tco2e",
            "LLMSpace_allocated_tco2e",
            "NE_allocated_tco2e",
            "DirtyBits_allocated_tco2e",
        ]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for component in COMPONENTS:
            qs = component_percentiles(samples[component])
            writer.writerow(
                {
                    "component": component,
                    "spacecarbon_p5_tco2e": f"{qs[5]:.9f}",
                    "spacecarbon_p10_tco2e": f"{qs[10]:.9f}",
                    "spacecarbon_p50_tco2e": f"{qs[50]:.9f}",
                    "spacecarbon_p90_tco2e": f"{qs[90]:.9f}",
                    "spacecarbon_p95_tco2e": f"{qs[95]:.9f}",
                    "LLMSpace_allocated_tco2e": f"{baselines['LLMSpace'][component]:.9f}",
                    "NE_allocated_tco2e": f"{baselines['NE'][component]:.9f}",
                    "DirtyBits_allocated_tco2e": f"{baselines['DirtyBits'][component]:.9f}",
                }
            )

    medians = {component: median(values) for component, values in samples.items()}
    median_total = sum(medians.values())
    md = [
        "# Compute Component Carbon Distribution Plots",
        "",
        "This file records the calculation used by `scripts/plot_evaluation_compute_component_distributions.py`.",
        "",
        "## Scope",
        "",
        "- Plotted components: GPU, CPU, Memory, Storage.",
        "- Unit: tCO2e manufacturing carbon.",
        "- OrbitalCarbon distributions are Monte Carlo outputs with the same sample count and seed used by Table 3.",
        "- Baseline papers do not provide GPU/CPU/memory/storage separable values in the Table 3 comparison frame.",
        "- Therefore LLMSpace, NE, and DirtyBits component markers are proportional allocations of each recomputed deterministic computing total using OrbitalCarbon component median shares.",
        (
            "- Baseline computing totals (LLMSpace/NE/DirtyBits): "
            f"{BASELINE_TOTAL_TCO2E['LLMSpace']:.9f}/"
            f"{BASELINE_TOTAL_TCO2E['NE']:.9f}/"
            f"{BASELINE_TOTAL_TCO2E['DirtyBits']:.9f} tCO2e."
        ),
        "",
        "## Main Assumptions",
        "",
        f"- GPU: {GPU_COUNT} NVIDIA H100 GPUs, {H100_DIE_AREA_CM2:.2f} cm2 die area each, 5nm proxy, Taiwan 2024--2025 hourly lifecycle CI.",
        f"- CPU: {CPU_COUNT} Intel Xeon 8480C CPUs, {CPU_EFFECTIVE_DIE_AREA_CM2:.2f} cm2 effective logic area each, 10nm proxy, United States/Ireland 50/50 2024--2025 hourly lifecycle CI.",
        f"- Memory: {HBM3_CAPACITY_GB:.0f} GB HBM3 with South Korea 2024--2025 hourly lifecycle CI plus {SYSTEM_DRAM_CAPACITY_GB:.0f} GB system DRAM with Table 1 Memory(DRAM) region-mixture CI.",
        f"- Storage: {SSD_CAPACITY_GB:.0f} GB enterprise NVMe SSD, using the Seagate Nytro 3530 row ({NYTRO_3530_SSD_EMBODIED_CARBON_GCO2E_PER_GB:.2f}/{NYTRO_3530_SSD_ENERGY_CARBON_REF_GCO2E_PER_GB:.2f}/{NYTRO_3530_SSD_OTHER_CARBON_GCO2E_PER_GB:.2f} g/GB embodied/energy/other).",
        "",
        "## Median Shares Used For Baseline Allocation",
        "",
        "| Component | OrbitalCarbon median | Median share | LLMSpace allocated | NE allocated | DirtyBits allocated |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for component in COMPONENTS:
        share = medians[component] / median_total
        md.append(
            f"| {component} | {medians[component]:.9f} | {share:.9f} | "
            f"{BASELINE_TOTAL_TCO2E['LLMSpace'] * share:.9f} | "
            f"{BASELINE_TOTAL_TCO2E['NE'] * share:.9f} | "
            f"{BASELINE_TOTAL_TCO2E['DirtyBits'] * share:.9f} |"
        )
    md.extend(
        [
            "",
            "## OrbitalCarbon Percentiles And Baselines",
            "",
            "| Component | P5 | P10 | P50 | P90 | P95 | LLMSpace | NE | DirtyBits |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for component in COMPONENTS:
        qs = component_percentiles(samples[component])
        md.append(
            f"| {component} | "
            + " | ".join(f"{qs[p]:.9f}" for p in PERCENTILES)
            + f" | {baselines['LLMSpace'][component]:.9f}"
            + f" | {baselines['NE'][component]:.9f}"
            + f" | {baselines['DirtyBits'][component]:.9f} |"
        )
    md.extend(
        [
            "",
            "## Output Figures",
            "",
            "- `Figures/evaluation_compute_component_distributions.pdf`",
            "- `Figures/evaluation_compute_component_distributions.png`",
            "- `Figures/evaluation_gpu_carbon_distribution.pdf`",
            "- `Figures/evaluation_cpu_carbon_distribution.pdf`",
            "- `Figures/evaluation_memory_carbon_distribution.pdf`",
            "- `Figures/evaluation_storage_carbon_distribution.pdf`",
            "",
        ]
    )
    (OUT_DATA / "compute_component_distribution_plots.md").write_text("\n".join(md))


def draw_component(
    ax: plt.Axes,
    component: str,
    values: Sequence[float],
    baselines: Mapping[str, Mapping[str, float]],
    *,
    show_ylabel: bool = True,
) -> None:
    arr = np.asarray(values, dtype=float)
    xs, density = kde_line(arr)
    baseline_values = [baselines[name][component] for name in ("LLMSpace", "NE", "DirtyBits")]
    xmin = min(float(arr.min()), min(baseline_values))
    xmax = max(float(arr.max()), max(baseline_values))
    padding = max((xmax - xmin) * 0.08, 0.004)
    ax.fill_between(xs, density, color="#6A8DFF", alpha=0.20, linewidth=0)
    ax.plot(xs, density, color="#2447B2", linewidth=2.0, label="OrbitalCarbon")
    colors = {
        "LLMSpace": "#B33A3A",
        "NE": "#2D8A57",
        "DirtyBits": "#7A4AA0",
    }
    linestyles = {
        "LLMSpace": "-",
        "NE": "--",
        "DirtyBits": ":",
    }
    for baseline in ("LLMSpace", "NE", "DirtyBits"):
        ax.axvline(
            baselines[baseline][component],
            color=colors[baseline],
            linestyle=linestyles[baseline],
            linewidth=1.9,
            label=baseline,
        )
    qs = component_percentiles(values)
    ax.axvspan(qs[5], qs[95], color="#6A8DFF", alpha=0.08, linewidth=0)
    ax.set_title(component, fontsize=11)
    ax.set_xlabel("Manufacturing carbon (tCO2e)")
    if show_ylabel:
        ax.set_ylabel("Probability density")
    ax.set_xlim(max(0.0, xmin - padding), xmax + padding)
    ax.grid(True, color="#D6DCE8", linewidth=0.8, alpha=0.75)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def plot_all(
    samples: Mapping[str, Sequence[float]],
    baselines: Mapping[str, Mapping[str, float]],
) -> None:
    OUT_FIG.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "axes.labelsize": 9,
            "axes.titlesize": 11,
            "xtick.labelsize": 8,
            "ytick.labelsize": 8,
            "legend.fontsize": 8,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
        }
    )

    fig, axes = plt.subplots(2, 2, figsize=(7.2, 5.2))
    for ax, component in zip(axes.flat, COMPONENTS):
        draw_component(
            ax,
            component,
            samples[component],
            baselines,
            show_ylabel=component in ("GPU", "Memory"),
        )
    handles, labels = axes.flat[0].get_legend_handles_labels()
    fig.subplots_adjust(top=0.88, bottom=0.16, hspace=0.52, wspace=0.28)
    fig.legend(handles, labels, loc="lower center", ncol=4, frameon=False)
    fig.suptitle(
        "Compute-component carbon distributions with baseline markers",
        fontsize=12,
        y=0.98,
    )
    for ext in ("pdf", "png", "svg"):
        fig.savefig(OUT_FIG / f"evaluation_compute_component_distributions.{ext}", dpi=300)
    plt.close(fig)

    file_stems = {
        "GPU": "evaluation_gpu_carbon_distribution",
        "CPU": "evaluation_cpu_carbon_distribution",
        "Memory": "evaluation_memory_carbon_distribution",
        "Storage": "evaluation_storage_carbon_distribution",
    }
    for component in COMPONENTS:
        fig, ax = plt.subplots(figsize=(4.2, 2.7), constrained_layout=True)
        draw_component(ax, component, samples[component], baselines)
        ax.legend(loc="best", frameon=False)
        for ext in ("pdf", "png", "svg"):
            fig.savefig(OUT_FIG / f"{file_stems[component]}.{ext}", dpi=300)
        plt.close(fig)


def main() -> None:
    samples = sample_components()
    baselines = baseline_allocations(samples)
    write_summary(samples, baselines)
    plot_all(samples, baselines)
    print(f"Wrote {OUT_DATA / 'compute_component_distribution_summary.csv'}")
    print(f"Wrote {OUT_DATA / 'compute_component_distribution_plots.md'}")
    print(f"Wrote figures under {OUT_FIG}")


if __name__ == "__main__":
    main()
