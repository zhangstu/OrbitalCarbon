#!/usr/bin/env python3
"""Compute the empirical-input and KDE-sampled results reported in Table 7.

Both paths propagate the same input marginals through the same accounting
equations.  The empirical-input path samples the collected observations
directly; the OrbitalCarbon path samples Gaussian KDEs fitted to those
observations.  Only manufacturing and launch are included.
"""

from __future__ import annotations

import csv
import json
import math
import random
import statistics
from bisect import bisect_left, bisect_right
from pathlib import Path
from statistics import NormalDist
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from compute_evaluation_table import (
    DATA,
    PAYLOAD_UTILIZATION_MIN_YEAR,
    PERCENTILES,
    read_ci_samples,
    read_hourly_lifecycle_ci_samples,
    read_payload_utilization,
)
from plot_yield_eps_kde_figure2_style import eps_values, yield_values


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "evaluation_table7"
SAMPLE_COUNT = 50_000
BASE_SEED = 20270707

COMPONENTS = (
    "Solar array",
    "Computing HW",
    "Cooling",
    "Battery",
    "Bus+comm.",
    "Total",
)

BASELINES: Dict[str, Dict[str, Optional[float]]] = {
    "LLMSpace": {
        "Solar array": 3.84,
        "Computing HW": 2.85,
        "Cooling": 4.70,
        "Battery": 1.14,
        "Bus+comm.": 4.04,
        "Total": 16.57,
    },
    "NE": {
        "Solar array": None,
        "Computing HW": 2.85,
        "Cooling": 4.70,
        "Battery": None,
        "Bus+comm.": 5.35,
        "Total": 12.90,
    },
    "DirtyBits": {
        "Solar array": 3.84,
        "Computing HW": 2.85,
        "Cooling": None,
        "Battery": 1.14,
        "Bus+comm.": 4.04,
        "Total": 11.87,
    },
}

FULL_UTILIZATION_LAUNCH_T = {
    "Solar array": 0.59,
    "Computing HW": 1.89,
    "Cooling": 2.41,
    "Battery": 0.51,
    "Bus+comm.": 2.41,
}


def percentile(values: Sequence[float], p: float) -> float:
    ordered = sorted(values)
    if not ordered:
        raise ValueError("percentile() received no values")
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * p / 100.0
    lo = int(rank)
    hi = min(lo + 1, len(ordered) - 1)
    fraction = rank - lo
    return ordered[lo] * (1.0 - fraction) + ordered[hi] * fraction


def percentiles(values: Sequence[float]) -> Dict[int, float]:
    return {p: percentile(values, p) for p in PERCENTILES}


def silverman_bandwidth(values: Sequence[float], scale: float = 1.0) -> float:
    if len(values) < 2:
        raise ValueError("KDE requires at least two observations")
    std = statistics.pstdev(values)
    if std <= 0.0:
        std = max(abs(values[0]) * 0.01, 1e-6)
    return max(scale * 1.06 * std * (len(values) ** -0.2), 1e-9)


def processor_part_kg(
    count: int,
    die_area_cm2: float,
    ci_gco2e_per_kwh: float,
    eps_kwh_per_cm2: float,
    yield_value: float,
    gps_g_per_cm2: float,
    mps_g_per_cm2: float,
) -> float:
    return (
        count
        * die_area_cm2
        / yield_value
        * (
            ci_gco2e_per_kwh * eps_kwh_per_cm2 / 1000.0
            + (gps_g_per_cm2 + mps_g_per_cm2) / 1000.0
        )
    )


def computing_hardware_kg(draw: Mapping[str, float], nand_reference_ci: float) -> float:
    gpu = processor_part_kg(
        8,
        8.14,
        draw["gpu_ci"],
        draw["eps_5nm"],
        draw["yield_5nm"],
        225.0,
        500.0,
    )
    cpu = processor_part_kg(
        2,
        16.0,
        draw["cpu_ci"],
        draw["eps_10nm"],
        draw["yield_10nm"],
        150.0,
        500.0,
    )
    hbm3 = 640.0 * (
        draw["hbm3_ci"] * 0.075 / 1000.0
        + 0.20872
    )
    dram_eps = 35.74 / 417.06
    dram_non_electric = (65.0 - 35.74) / 1000.0
    system_dram = 2048.0 * (
        draw["dram_ci"] * dram_eps / 1000.0
        + dram_non_electric
    )
    storage = 30720.0 * (
        4.25 * draw["nand_ci"] / nand_reference_ci
        + 2.02
    ) / 1000.0
    subtotal = gpu + cpu + hbm3 + system_dram + storage
    return subtotal * 1.10


def load_empirical_inputs() -> Dict[str, List[float]]:
    memory_storage = read_ci_samples(
        DATA / "memory_storage_manufacturing_ci_samples_2024_2025.csv",
        "technology",
    )
    solar = read_ci_samples(DATA / "solar_manufacturing_ci_samples_2025.csv")
    gpu_ci, _ = read_hourly_lifecycle_ci_samples("TW")
    cpu_us_ci, _ = read_hourly_lifecycle_ci_samples("US")
    cpu_ie_ci, _ = read_hourly_lifecycle_ci_samples("IE")
    hbm3_ci, _ = read_hourly_lifecycle_ci_samples("KR")
    payload, _, _ = read_payload_utilization(
        DATA / "falcon9_payload_utilization_leo_percent.csv",
        PAYLOAD_UTILIZATION_MIN_YEAR,
    )
    eps = eps_values()
    yields = yield_values()
    return {
        "gpu_ci": gpu_ci,
        "cpu_ci": cpu_us_ci + cpu_ie_ci,
        "hbm3_ci": hbm3_ci,
        "dram_ci": memory_storage["Memory(DRAM)"],
        "nand_ci": memory_storage["Storage(NAND)"],
        "solar_ci": solar["all"],
        "payload_utilization": payload,
        "eps_5nm": eps["5nm"],
        "yield_5nm": yields["5nm"],
        "eps_10nm": eps["10nm"],
        "yield_10nm": yields["10nm"],
    }


def stratified_uniforms(count: int, seed: int) -> List[float]:
    rng = random.Random(seed)
    uniforms = [(index + rng.random()) / count for index in range(count)]
    rng.shuffle(uniforms)
    return uniforms


def empirical_inverse_samples(
    values: Sequence[float], uniforms: Sequence[float]
) -> List[float]:
    ordered = sorted(values)
    count = len(ordered)
    return [
        ordered[min(int(value * count), count - 1)]
        for value in uniforms
    ]


def read_density_grid(
    path: Path,
    x_column: str,
    density_column: str,
    group_column: Optional[str] = None,
    group_value: Optional[str] = None,
) -> Tuple[List[float], List[float]]:
    points: List[Tuple[float, float]] = []
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            if group_column is not None and row[group_column] != group_value:
                continue
            x = float(row[x_column])
            density = max(0.0, float(row[density_column]))
            if math.isfinite(x) and math.isfinite(density):
                points.append((x, density))
    points.sort()
    if len(points) < 2:
        raise ValueError(f"No usable KDE grid in {path}")
    return [point[0] for point in points], [point[1] for point in points]


def grid_inverse_samples(
    xs: Sequence[float],
    densities: Sequence[float],
    uniforms: Sequence[float],
) -> List[float]:
    cumulative = [0.0]
    for index in range(1, len(xs)):
        width = xs[index] - xs[index - 1]
        area = 0.5 * (densities[index - 1] + densities[index]) * width
        cumulative.append(cumulative[-1] + max(0.0, area))
    total = cumulative[-1]
    if total <= 0.0:
        raise ValueError("KDE grid has non-positive integrated density")

    samples: List[float] = []
    for uniform in uniforms:
        target = uniform * total
        high = min(
            max(bisect_left(cumulative, target, 1), 1),
            len(xs) - 1,
        )
        low = high - 1
        segment_area = cumulative[high] - cumulative[low]
        fraction = (
            0.0
            if segment_area <= 0.0
            else (target - cumulative[low]) / segment_area
        )
        samples.append(xs[low] + fraction * (xs[high] - xs[low]))
    return samples


def gaussian_kde_samples(
    values: Sequence[float],
    bandwidth: float,
    center_uniforms: Sequence[float],
    noise_uniforms: Sequence[float],
) -> List[float]:
    centers = empirical_inverse_samples(values, center_uniforms)
    normal = NormalDist()
    epsilon = 1e-12
    return [
        center
        + bandwidth
        * normal.inv_cdf(min(1.0 - epsilon, max(epsilon, uniform)))
        for center, uniform in zip(centers, noise_uniforms)
    ]


def build_draw_sequences(
    empirical: Mapping[str, Sequence[float]],
) -> Tuple[
    Dict[str, List[float]],
    Dict[str, List[float]],
    Dict[str, Dict[str, object]],
]:
    grid_specs = {
        "dram_ci": (
            DATA / "memory_storage_manufacturing_ci_kde_2024_2025.csv",
            "carbonIntensity",
            "kdeDensity",
            "technology",
            "Memory(DRAM)",
        ),
        "nand_ci": (
            DATA / "memory_storage_manufacturing_ci_kde_2024_2025.csv",
            "carbonIntensity",
            "kdeDensity",
            "technology",
            "Storage(NAND)",
        ),
        "solar_ci": (
            DATA / "solar_manufacturing_ci_kde_2025.csv",
            "carbonIntensity",
            "sampledKdeDensity",
            None,
            None,
        ),
        "payload_utilization": (
            DATA / "payload_utilization_kde.csv",
            "payloadUtilization",
            "kdeDensity",
            None,
            None,
        ),
        "eps_5nm": (
            DATA / "eps_kde_figure2_style.csv",
            "x",
            "kdeDensity",
            "series",
            "5nm",
        ),
        "yield_5nm": (
            DATA / "yield_kde_figure2_style.csv",
            "x",
            "kdeDensity",
            "series",
            "5nm",
        ),
        "eps_10nm": (
            DATA / "eps_kde_figure2_style.csv",
            "x",
            "kdeDensity",
            "series",
            "10nm",
        ),
        "yield_10nm": (
            DATA / "yield_kde_figure2_style.csv",
            "x",
            "kdeDensity",
            "series",
            "10nm",
        ),
    }
    empirical_draws: Dict[str, List[float]] = {}
    kde_draws: Dict[str, List[float]] = {}
    details: Dict[str, Dict[str, object]] = {}

    for index, (name, values) in enumerate(empirical.items()):
        variable_seed = BASE_SEED + 1009 * (index + 1)
        uniforms = stratified_uniforms(SAMPLE_COUNT, variable_seed)
        empirical_draws[name] = empirical_inverse_samples(values, uniforms)
        bandwidth_scale = (
            0.9 if name.startswith(("eps_", "yield_")) else 1.0
        )
        bandwidth = silverman_bandwidth(values, bandwidth_scale)
        grid_spec = grid_specs.get(name)
        if grid_spec is not None:
            path, x_column, density_column, group_column, group_value = grid_spec
            xs, densities = read_density_grid(
                path,
                x_column,
                density_column,
                group_column,
                group_value,
            )
            kde_draws[name] = grid_inverse_samples(xs, densities, uniforms)
            kde_source = str(path.relative_to(ROOT))
        else:
            noise_uniforms = stratified_uniforms(
                SAMPLE_COUNT,
                variable_seed + 500_000,
            )
            kde_draws[name] = gaussian_kde_samples(
                values,
                bandwidth,
                uniforms,
                noise_uniforms,
            )
            kde_source = "Gaussian kernel resampling fitted in Table 7 script"
        if name == "payload_utilization":
            kde_draws[name] = [
                max(value, 1e-12) for value in kde_draws[name]
            ]
        details[name] = {
            "sample_count": len(values),
            "stratified_seed": variable_seed,
            "bandwidth": bandwidth,
            "kde_source": kde_source,
        }
    return empirical_draws, kde_draws, details


def simulate(
    draws: Mapping[str, Sequence[float]],
    empirical: Mapping[str, Sequence[float]],
) -> Dict[str, List[float]]:
    samples = {component: [] for component in COMPONENTS}
    nand_reference_ci = percentile(empirical["nand_ci"], 50)
    solar_reference_ci = statistics.fmean(empirical["solar_ci"])

    for index in range(SAMPLE_COUNT):
        realization = {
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
        computing_mfg_t = computing_hardware_kg(
            realization, nand_reference_ci
        ) / 1000.0
        solar_ci = draws["solar_ci"][index]
        solar_mfg_t = 3.25 * (
            (1.0 - 0.407)
            + 0.407 * solar_ci / solar_reference_ci
        )
        utilization = draws["payload_utilization"][index]

        component_mfg_t = {
            "Solar array": solar_mfg_t,
            "Computing HW": computing_mfg_t,
            "Cooling": 2.29,
            "Battery": 0.63,
            "Bus+comm.": 1.63,
        }
        total = 0.0
        for component, full_util_launch_t in FULL_UTILIZATION_LAUNCH_T.items():
            value = component_mfg_t[component] + full_util_launch_t / utilization
            samples[component].append(value)
            total += value
        samples["Total"].append(total)
    return samples


def percentage_error(estimate: float, reference: float) -> float:
    return (estimate - reference) / reference * 100.0


def write_results(
    ground_truth: Mapping[str, Mapping[int, float]],
    spacecarbon: Mapping[str, Mapping[int, float]],
    draw_details: Mapping[str, Mapping[str, object]],
    empirical: Mapping[str, Sequence[float]],
) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    percentile_columns = [f"p{p}" for p in PERCENTILES]
    rows: List[Dict[str, str]] = []

    def append_row(
        component: str,
        source: str,
        metric: str,
        values: Optional[Mapping[int, float]],
    ) -> None:
        row = {
            "component": component,
            "source": source,
            "metric": metric,
        }
        for p, column in zip(PERCENTILES, percentile_columns):
            row[column] = "" if values is None else f"{values[p]:.9f}"
        rows.append(row)

    for component in COMPONENTS:
        gt = ground_truth[component]
        sc = spacecarbon[component]
        append_row(component, "Ground truth", "tCO2e", gt)
        for baseline, component_values in BASELINES.items():
            value = component_values[component]
            if value is None:
                append_row(component, baseline, "tCO2e", None)
                append_row(
                    component,
                    f"{baseline} triangle",
                    "signed_error_percent",
                    None,
                )
                continue
            baseline_values = {p: value for p in PERCENTILES}
            errors = {
                p: percentage_error(value, gt[p])
                for p in PERCENTILES
            }
            append_row(component, baseline, "tCO2e", baseline_values)
            append_row(
                component,
                f"{baseline} triangle",
                "signed_error_percent",
                errors,
            )
        append_row(component, "OrbitalCarbon", "tCO2e", sc)
        append_row(
            component,
            "OrbitalCarbon triangle",
            "signed_error_percent",
            {
                p: percentage_error(sc[p], gt[p])
                for p in PERCENTILES
            },
        )

    csv_path = OUT / "table7_empirical_kde_results.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["component", "source", "metric", *percentile_columns],
        )
        writer.writeheader()
        writer.writerows(rows)

    def latex_value(value: float) -> str:
        return f"{value:.2f}"

    def latex_error(value: float) -> str:
        return f"{value:+.1f}\\%"

    def latex_block(
        components: Sequence[str],
        close_tabular: bool = False,
    ) -> str:
        lines: List[str] = []

        ground_truth_cells = [
            "\\textcolor{blue}{Empirical reference distribution}"
        ]
        for component in components:
            ground_truth_cells.extend(
                latex_value(ground_truth[component][p])
                for p in PERCENTILES
            )
        lines.append(" & ".join(ground_truth_cells) + " \\\\")
        lines.append("\\thickhline")

        for baseline, component_values in BASELINES.items():
            value_cells = [baseline]
            for index, component in enumerate(components):
                column_format = "c|" if index < len(components) - 1 else "c"
                value = component_values[component]
                formatted = "--" if value is None else latex_value(value)
                value_cells.append(
                    f"\\multicolumn{{5}}{{{column_format}}}{{{formatted}}}"
                )
            lines.append(" & ".join(value_cells) + " \\\\")

            error_cells = [f"{baseline} $\\triangle$ (\\%)"]
            for component in components:
                value = component_values[component]
                if value is None:
                    error_cells.extend("--" for _ in PERCENTILES)
                else:
                    error_cells.extend(
                        latex_error(
                            percentage_error(
                                value, ground_truth[component][p]
                            )
                        )
                        for p in PERCENTILES
                    )
            lines.append(" & ".join(error_cells) + " \\\\")
            lines.append("\\hline")

        spacecarbon_cells = ["OrbitalCarbon"]
        for component in components:
            spacecarbon_cells.extend(
                latex_value(spacecarbon[component][p])
                for p in PERCENTILES
            )
        lines.append(" & ".join(spacecarbon_cells) + " \\\\")

        spacecarbon_error_cells = ["OrbitalCarbon $\\triangle$ (\\%)"]
        for component in components:
            spacecarbon_error_cells.extend(
                latex_error(
                    percentage_error(
                        spacecarbon[component][p],
                        ground_truth[component][p],
                    )
                )
                for p in PERCENTILES
            )
        lines.append(" & ".join(spacecarbon_error_cells) + " \\\\")
        lines.append("\\hline")
        if close_tabular:
            lines.append("\\end{tabular}")
        return "\n".join(lines) + "\n"

    top_rows_path = OUT / "table7_top_rows.tex"
    bottom_rows_path = OUT / "table7_bottom_rows.tex"
    top_rows_path.write_text(
        latex_block(("Solar array", "Computing HW", "Cooling")),
        encoding="utf-8",
    )
    bottom_rows_path.write_text(
        latex_block(
            ("Battery", "Bus+comm.", "Total"),
            close_tabular=True,
        ),
        encoding="utf-8",
    )

    metadata = {
        "sample_count_per_path": SAMPLE_COUNT,
        "base_seed": BASE_SEED,
        "sampling_design": (
            "Independent stratified marginal CDF draws with common probability "
            "points for the empirical and KDE paths; payload utilization is "
            "shared by all components within a realization."
        ),
        "included_stages": ["manufacturing", "launch"],
        "ground_truth_definition": (
            "Empirical-input accounting benchmark obtained by independently "
            "propagating the unsmoothed empirical marginal CDFs; this is not "
            "a direct measurement of component emissions."
        ),
        "spacecarbon_definition": (
            "Accounting distribution obtained by sampling KDE curves fitted "
            "to the same input marginals. Saved bounded density grids are used "
            "where available; Gaussian kernel fits are constructed for the "
            "regional processor and HBM carbon-intensity inputs."
        ),
        "error_definition": (
            "(estimate - ground_truth) / ground_truth * 100; negative values "
            "denote underestimation"
        ),
        "total_definition": (
            "Components are summed within each realization before percentiles "
            "are calculated."
        ),
        "input_sample_counts": {
            name: len(values) for name, values in empirical.items()
        },
        "kde_bandwidths": {
            name: details["bandwidth"]
            for name, details in draw_details.items()
        },
        "draw_details": draw_details,
        "result_csv": str(csv_path.relative_to(ROOT)),
        "latex_rows": [
            str(top_rows_path.relative_to(ROOT)),
            str(bottom_rows_path.relative_to(ROOT)),
        ],
    }
    (OUT / "table7_empirical_kde_metadata.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def write_analytical_consistency_outputs(
    empirical_reference: Mapping[str, Mapping[int, float]],
    orbitalcarbon: Mapping[str, Mapping[int, float]],
    empirical_reference_samples: Mapping[str, Sequence[float]],
) -> None:
    """Write the reconstruction and matched-boundary results used in Table 5."""

    OUT.mkdir(parents=True, exist_ok=True)

    reconstruction_rows: List[Dict[str, str]] = []
    reconstruction_latex: List[str] = []
    for component in COMPONENTS:
        deviations = {
            p: percentage_error(
                orbitalcarbon[component][p],
                empirical_reference[component][p],
            )
            for p in PERCENTILES
        }
        max_abs_deviation = max(abs(value) for value in deviations.values())
        reconstruction_rows.append(
            {
                "component": component,
                **{
                    f"empirical_p{p}": f"{empirical_reference[component][p]:.9f}"
                    for p in PERCENTILES
                },
                **{
                    f"orbitalcarbon_p{p}": f"{orbitalcarbon[component][p]:.9f}"
                    for p in PERCENTILES
                },
                "max_abs_reconstruction_deviation_percent": (
                    f"{max_abs_deviation:.9f}"
                ),
            }
        )
        cells = [component]
        cells.extend(
            f"{empirical_reference[component][p]:.2f}"
            for p in PERCENTILES
        )
        cells.extend(
            f"{orbitalcarbon[component][p]:.2f}"
            for p in PERCENTILES
        )
        cells.append(f"{max_abs_deviation:.1f}\\%")
        reconstruction_latex.append(" & ".join(cells) + " \\\\")

    reconstruction_csv = OUT / "table5_distribution_reconstruction.csv"
    reconstruction_fields = [
        "component",
        *[f"empirical_p{p}" for p in PERCENTILES],
        *[f"orbitalcarbon_p{p}" for p in PERCENTILES],
        "max_abs_reconstruction_deviation_percent",
    ]
    with reconstruction_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=reconstruction_fields)
        writer.writeheader()
        writer.writerows(reconstruction_rows)

    reconstruction_latex_path = OUT / "table5_reconstruction_rows.tex"
    reconstruction_latex_path.write_text(
        "\n".join([*reconstruction_latex, "\\thickhline"]) + "\n",
        encoding="utf-8",
    )

    common_components = ("Computing HW", "Bus+comm.")
    common_reference_samples = [
        sum(
            empirical_reference_samples[component][index]
            for component in common_components
        )
        for index in range(SAMPLE_COUNT)
    ]
    ordered_common_reference = sorted(common_reference_samples)
    common_reference_median = percentile(common_reference_samples, 50)

    baseline_rows: List[Dict[str, str]] = []
    baseline_latex: List[str] = []
    for baseline, component_values in BASELINES.items():
        point_estimate = sum(
            float(component_values[component])
            for component in common_components
            if component_values[component] is not None
        )
        difference_from_median = percentage_error(
            point_estimate,
            common_reference_median,
        )
        count_at_or_below = bisect_right(
            ordered_common_reference,
            point_estimate,
        )
        percentile_rank = (
            100.0 * count_at_or_below / len(ordered_common_reference)
        )
        baseline_rows.append(
            {
                "method": baseline,
                "common_components": " + ".join(common_components),
                "point_estimate_tco2": f"{point_estimate:.9f}",
                "empirical_median_tco2": f"{common_reference_median:.9f}",
                "relative_position_vs_median_percent": (
                    f"{difference_from_median:.9f}"
                ),
                "empirical_percentile_rank_percent": f"{percentile_rank:.9f}",
                "empirical_draws_at_or_below": str(count_at_or_below),
                "empirical_draw_count": str(len(ordered_common_reference)),
            }
        )
        rank_cell = (
            "$<0.01$"
            if count_at_or_below == 0
            else f"{percentile_rank:.1f}"
        )
        baseline_latex.append(
            " & ".join(
                [
                    baseline,
                    f"{point_estimate:.2f}",
                    f"{common_reference_median:.2f}",
                    f"{difference_from_median:+.1f}\\%",
                    rank_cell,
                ]
            )
            + " \\\\"
        )

    baseline_csv = OUT / "table5_common_boundary_baselines.csv"
    baseline_fields = [
        "method",
        "common_components",
        "point_estimate_tco2",
        "empirical_median_tco2",
        "relative_position_vs_median_percent",
        "empirical_percentile_rank_percent",
        "empirical_draws_at_or_below",
        "empirical_draw_count",
    ]
    with baseline_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=baseline_fields)
        writer.writeheader()
        writer.writerows(baseline_rows)

    baseline_latex_path = OUT / "table5_common_boundary_rows.tex"
    baseline_latex_path.write_text(
        "\n".join([*baseline_latex, "\\thickhline"]) + "\n",
        encoding="utf-8",
    )

    metadata = {
        "evaluation_type": (
            "distribution reconstruction and analytical consistency"
        ),
        "empirical_reference_definition": (
            "Bottom-up propagation of the unsmoothed empirical input "
            "marginals through the accounting equations; not a direct "
            "measurement of system or component emissions."
        ),
        "orbitalcarbon_definition": (
            "Monte Carlo propagation of KDEs fitted to the same empirical "
            "input marginals through the same accounting equations."
        ),
        "reconstruction_deviation_definition": (
            "Percentile-wise relative difference between the KDE-propagated "
            "and empirical-input accounting distributions. It is an "
            "implementation-consistency diagnostic, not an accuracy error."
        ),
        "common_boundary_components": list(common_components),
        "common_boundary_empirical_median_tco2": common_reference_median,
        "percentile_rank_definition": (
            "Percentage of empirical-reference realizations on the common "
            "component boundary that are less than or equal to the "
            "deterministic point estimate."
        ),
        "interpretation_limitations": [
            (
                "No independent system-level emissions measurements are "
                "used, so the evaluation does not establish real-world "
                "accuracy or superiority over baselines."
            ),
            (
                "Deterministic baseline values are compared only with the "
                "empirical median and located by percentile rank; distances "
                "to upper percentiles are not treated as prediction errors."
            ),
            (
                "Numerical baseline comparisons use only Computing HW and "
                "Bus+comm., the component intersection shared by all methods."
            ),
        ],
        "outputs": {
            "reconstruction_csv": str(reconstruction_csv.relative_to(ROOT)),
            "reconstruction_latex": str(
                reconstruction_latex_path.relative_to(ROOT)
            ),
            "common_boundary_csv": str(baseline_csv.relative_to(ROOT)),
            "common_boundary_latex": str(
                baseline_latex_path.relative_to(ROOT)
            ),
        },
    }
    (OUT / "table5_analytical_consistency_metadata.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def print_summary(
    ground_truth: Mapping[str, Mapping[int, float]],
    spacecarbon: Mapping[str, Mapping[int, float]],
) -> None:
    print(
        "component,gt_p5,gt_p20,gt_p50,gt_p80,gt_p95,"
        "sc_p5,sc_p20,sc_p50,sc_p80,sc_p95"
    )
    for component in COMPONENTS:
        values = [
            component,
            *[f"{ground_truth[component][p]:.9f}" for p in PERCENTILES],
            *[f"{spacecarbon[component][p]:.9f}" for p in PERCENTILES],
        ]
        print(",".join(values))


def main() -> None:
    empirical = load_empirical_inputs()
    empirical_draws, kde_draws, draw_details = build_draw_sequences(empirical)
    ground_truth_samples = simulate(empirical_draws, empirical)
    spacecarbon_samples = simulate(kde_draws, empirical)
    ground_truth = {
        component: percentiles(values)
        for component, values in ground_truth_samples.items()
    }
    spacecarbon = {
        component: percentiles(values)
        for component, values in spacecarbon_samples.items()
    }
    write_results(
        ground_truth,
        spacecarbon,
        draw_details,
        empirical,
    )
    write_analytical_consistency_outputs(
        ground_truth,
        spacecarbon,
        ground_truth_samples,
    )
    print_summary(ground_truth, spacecarbon)


if __name__ == "__main__":
    main()
