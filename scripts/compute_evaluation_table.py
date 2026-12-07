#!/usr/bin/env python3
"""Compute Evaluation Table 3 values for OrbitalCarbon.

The script uses the COTS Starlink-V1 + DGX H100 configuration from LLMSpace
Table 6 as the deterministic comparison frame, then applies the uncertainty
models introduced in OrbitalCarbon to produce percentile estimates.
"""

from __future__ import annotations

import csv
import json
import random
import re
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "data" / "evaluation_table3"
PERCENTILES = (5, 20, 50, 80, 95)
PERCENTILE_LABELS = {
    5: "5th",
    20: "20th",
    50: "Median",
    80: "80th",
    95: "95th",
}
SAMPLE_COUNT = 50_000
SEED = 20270707
PAYLOAD_UTILIZATION_MIN_YEAR = 2024
HOURLY_LIFECYCLE_CI_COL = "Carbon intensity gCO₂eq/kWh (Life cycle)"
CI_YEARS = (2024, 2025)


def read_ci_samples(path: Path, group_col: Optional[str] = None) -> Dict[str, List[float]]:
    groups: Dict[str, List[float]] = {}
    with path.open(newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            group = row[group_col] if group_col else "all"
            groups.setdefault(group, []).append(float(row["carbonIntensity"]))
    return groups


def summarize_numeric_samples(values: Sequence[float]) -> Dict[str, float]:
    return {
        "sample_count": float(len(values)),
        "min": min(values),
        "p20": percentile(values, 20),
        "median": percentile(values, 50),
        "p80": percentile(values, 80),
        "max": max(values),
    }


def read_hourly_lifecycle_ci_samples(
    zone_code: str, years: Sequence[int] = CI_YEARS
) -> Tuple[List[float], Dict[str, object]]:
    samples: List[float] = []
    year_stats: Dict[str, Dict[str, float]] = {}
    source_files: List[str] = []
    for year in years:
        path = DATA / f"snapshots_2026-02-10_{zone_code}-{year}-hourly.csv"
        if not path.exists():
            raise FileNotFoundError(path)
        year_values: List[float] = []
        with path.open(newline="") as f:
            reader = csv.DictReader(f)
            if HOURLY_LIFECYCLE_CI_COL not in (reader.fieldnames or []):
                raise ValueError(f"{path} is missing {HOURLY_LIFECYCLE_CI_COL}")
            for row in reader:
                value = row[HOURLY_LIFECYCLE_CI_COL]
                if value == "":
                    continue
                year_values.append(float(value))
        if not year_values:
            raise ValueError(f"No lifecycle CI values found in {path}")
        samples.extend(year_values)
        source_files.append(str(path.relative_to(ROOT)))
        year_stats[str(year)] = summarize_numeric_samples(year_values)
    stats: Dict[str, object] = {
        "zone_code": zone_code,
        "years": [int(year) for year in years],
        "source_files": source_files,
        "year_stats": year_stats,
        "combined_stats": summarize_numeric_samples(samples),
    }
    return samples, stats


def read_kde_grid(path: Path, series: str) -> Tuple[List[float], List[float]]:
    xs: List[float] = []
    weights: List[float] = []
    with path.open(newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row["series"] != series:
                continue
            xs.append(float(row["x"]))
            weights.append(max(0.0, float(row["kdeDensity"])))
    if not xs or sum(weights) <= 0:
        raise ValueError(f"No usable KDE grid for {series} in {path}")
    return xs, weights


def weighted_percentile(values: Sequence[float], weights: Sequence[float], p: float) -> float:
    if not values or not weights or len(values) != len(weights):
        raise ValueError("weighted_percentile() received invalid values/weights")
    pairs = sorted(
        (value, max(0.0, weight)) for value, weight in zip(values, weights)
    )
    total = sum(weight for _, weight in pairs)
    if total <= 0:
        raise ValueError("weighted_percentile() received non-positive total weight")
    threshold = total * p / 100.0
    cumulative = 0.0
    for value, weight in pairs:
        cumulative += weight
        if cumulative >= threshold:
            return value
    return pairs[-1][0]


def weighted_median(values: Sequence[float], weights: Sequence[float]) -> float:
    return weighted_percentile(values, weights, 50)


def read_payload_utilization(
    path: Path, min_year: int
) -> Tuple[List[float], Dict[str, float], List[Dict[str, str]]]:
    values: List[float] = []
    all_years: List[int] = []
    used_rows: List[Dict[str, str]] = []
    with path.open(newline="") as f:
        reader = csv.DictReader(f)
        for source_row_number, row in enumerate(reader, start=2):
            match = re.search(r"(20\d{2})", row["Launch_Date"])
            if not match:
                continue
            year = int(match.group(1))
            all_years.append(year)
            if year < min_year:
                continue
            utilization = float(row["Payload_Utilization"])
            if 0.0 < utilization <= 1.0:
                values.append(utilization)
                used_rows.append(
                    {
                        "source_file": str(path.relative_to(ROOT)),
                        "source_row_number": str(source_row_number),
                        "launch_year": str(year),
                        "Launch_Tag": row["Launch_Tag"],
                        "Launch_Date": row["Launch_Date"],
                        "Mission": row["Mission"],
                        "Variant": row["Variant"],
                        "Category": row["Category"],
                        "Orbit_Class": row["Orbit_Class"],
                        "OrbPay_t": row["OrbPay_t"],
                        "Capacity_kg": row["Capacity_kg"],
                        "Payload_Utilization": row["Payload_Utilization"],
                        "Payload_Utilization_Percent": row[
                            "Payload_Utilization_Percent"
                        ],
                    }
                )
    if not values:
        raise ValueError(f"No payload utilization values after year filtering {path}")
    stats = {
        "sample_count": float(len(values)),
        "source_row_year_min": float(min(all_years)),
        "source_row_year_max": float(max(all_years)),
        "filtered_year_min": float(min_year),
        "utilization_min": min(values),
        "utilization_p5": percentile(values, 5),
        "utilization_p20": percentile(values, 20),
        "utilization_median": percentile(values, 50),
        "utilization_p80": percentile(values, 80),
        "utilization_p95": percentile(values, 95),
        "utilization_max": max(values),
    }
    return values, stats, used_rows


def percentile(values: Sequence[float], p: float) -> float:
    if not values:
        raise ValueError("percentile() received no values")
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * p / 100.0
    lo = int(rank)
    hi = min(lo + 1, len(ordered) - 1)
    frac = rank - lo
    return ordered[lo] * (1.0 - frac) + ordered[hi] * frac


def percentiles(values: Sequence[float]) -> Dict[int, float]:
    return {p: percentile(values, p) for p in PERCENTILES}


def median(values: Sequence[float]) -> float:
    return percentile(values, 50)


def percentile_key(p: int) -> str:
    if p == 50:
        return "median"
    return f"p{p}"


def percentile_markdown_header(first_column: str) -> List[str]:
    return [first_column] + [PERCENTILE_LABELS[p] for p in PERCENTILES]


def is_deterministic_percentile_row(qs: Mapping[int, float]) -> bool:
    return abs(qs[PERCENTILES[-1]] - qs[PERCENTILES[0]]) < 1e-12


def fmt_spacecarbon_latex_cells(qs: Mapping[int, float]) -> List[str]:
    if is_deterministic_percentile_row(qs):
        return [f"\\multicolumn{{5}}{{c|}}{{{fmt_value(qs[50])}}}"]
    return [fmt_value(qs[p]) for p in PERCENTILES]


def fmt_value(value: Optional[float]) -> str:
    if value is None:
        return "--"
    return f"{value:.2f}"


def fmt_delta_tuple(value: Optional[float], qs: Mapping[int, float]) -> str:
    if value is None:
        return "--"
    deltas = []
    for p in PERCENTILES:
        q = qs[p]
        delta = (value - q) / q * 100.0
        if abs(delta) < 0.05:
            delta = 0.0
        deltas.append(delta)
    body = "/".join(f"{delta:.1f}" for delta in deltas)
    return f"({body})\\%"


def fmt_interval(qs: Mapping[int, float]) -> str:
    return (
        f"{fmt_value(qs[50])} "
        f"[{fmt_value(qs[PERCENTILES[0]])},{fmt_value(qs[PERCENTILES[-1]])}]"
    )


def fmt_latex_interval(qs: Mapping[int, float]) -> str:
    return fmt_interval(qs)


def sum_present(values: Iterable[Optional[float]]) -> Optional[float]:
    present = [value for value in values if value is not None]
    if not present:
        return None
    return sum(present)


def write_csv(path: Path, rows: Sequence[Mapping[str, str]]) -> None:
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def kg_to_t(value_kg: float) -> float:
    return value_kg / 1000.0


def t_to_kg(value_t: float) -> float:
    return value_t * 1000.0


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)

    memstor_ci = read_ci_samples(
        DATA / "memory_storage_manufacturing_ci_samples_2024_2025.csv", "technology"
    )
    solar_ci = read_ci_samples(DATA / "solar_manufacturing_ci_samples_2025.csv")
    (
        payload_utilization,
        payload_utilization_stats,
        payload_utilization_used_rows,
    ) = read_payload_utilization(
        DATA / "falcon9_payload_utilization_leo_percent.csv",
        PAYLOAD_UTILIZATION_MIN_YEAR,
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

    gpu_ci, gpu_ci_stats = read_hourly_lifecycle_ci_samples("TW")
    hbm3_ci, hbm3_ci_stats = read_hourly_lifecycle_ci_samples("KR")
    cpu_us_ci, cpu_us_ci_stats = read_hourly_lifecycle_ci_samples("US")
    cpu_ie_ci, cpu_ie_ci_stats = read_hourly_lifecycle_ci_samples("IE")
    cpu_ci = cpu_us_ci + cpu_ie_ci
    dram_ci = memstor_ci["Memory(DRAM)"]
    nand_ci = memstor_ci["Storage(NAND)"]
    solar_ci_all = solar_ci["all"]

    med_gpu_ci = median(gpu_ci)
    med_hbm3_ci = median(hbm3_ci)
    med_cpu_ci = median(cpu_ci)
    med_cpu_us_ci = median(cpu_us_ci)
    med_cpu_ie_ci = median(cpu_ie_ci)
    med_dram_ci = median(dram_ci)
    med_nand_ci = median(nand_ci)
    med_solar_ci = median(solar_ci_all)
    mean_solar_ci = sum(solar_ci_all) / len(solar_ci_all)
    med_eps_5nm = weighted_median(eps_5nm_x, eps_5nm_w)
    med_yield_5nm = weighted_median(yield_5nm_x, yield_5nm_w)
    med_eps_10nm = weighted_median(eps_10nm_x, eps_10nm_w)
    med_yield_10nm = weighted_median(yield_10nm_x, yield_10nm_w)

    # Deterministic evaluation constants.
    constants = {
        "system": {
            "satellite_class": "Starlink-V1-class",
            "compute_node": "NVIDIA DGX H100 COTS node",
            "rad_hard_included": False,
            "baseline_source": "LLMSpace Table 6 COTS configuration",
        },
        "launch": {
            "falcon9_payload_capacity_kg": 22800.0,
            "falcon9_full_utilization_launch_intensity_kgco2e_per_kg": 14.5,
            "falcon9_second_stage_fairing_reentry_mass_kg": 5700.0,
            "dirtybits_falcon9_payload_mass_kg": 17500.0,
            "dirtybits_falcon9_second_stage_fairing_reentry_mass_kg": 5700.0,
            "reentry_factor_kgco2e_per_reentering_kg": 119.2,
            "payload_utilization_source": "data/falcon9_payload_utilization_leo_percent.csv",
            "payload_utilization_year_filter": f"Launch_Date year >= {PAYLOAD_UTILIZATION_MIN_YEAR}",
            "payload_utilization_data_used": "data/evaluation_table3/launch_payload_utilization_data_used.csv",
            "payload_utilization_sampling": "Empirical resampling with replacement, used only for OrbitalCarbon uncertainty",
            "payload_utilization_stats": payload_utilization_stats,
            "payload_mass_kg_from_llmspace_launch_allocation": None,
        },
        "baseline_kg": {
            "llmspace_cots_computing_hw_kg": 960.0,
        },
        "spacecarbon_calibration_kg": {
            "battery_mfg_kg": 630.0,
            "radiative_cooling_mfg_kg": 2290.0,
            "satellite_bus_comm_mfg_kg": 1630.0,
        },
        "solar_array_mfg": {
            "baseline_mfg_kgco2e": 3250.0,
            "electricity_share": 0.407,
            "reference_ci_gco2e_per_kwh": mean_solar_ci,
            "reference_ci_statistic": "mean of production-weighted 2025 solar manufacturing CI samples",
        },
        "computing_detail_constants": {
            "gpu_count": 8,
            "h100_die_area_cm2": 8.14,
            "logic_node": "5nm proxy for 4nm COTS H100",
            "gps_5nm_g_per_cm2": 225.0,
            "mps_5nm_g_per_cm2": 500.0,
            "gpu_ci_source": "Taiwan 2024--2025 hourly lifecycle CI",
            "cpu_count": 2,
            "cpu_model": "Intel Xeon Platinum 8480C",
            "cpu_effective_die_area_cm2": 16.0,
            "cpu_logic_node": "10nm proxy for Intel 7 Sapphire Rapids",
            "gps_10nm_g_per_cm2": 150.0,
            "mps_10nm_g_per_cm2": 500.0,
            "cpu_ci_region_mix": "United States 50%, Ireland 50%, 2024--2025 hourly lifecycle CI",
            "hbm3_capacity_gb": 640.0,
            "hbm3_eps_over_bd_kwh_per_gb": 0.075,
            "hbm3_non_electric_kgco2e_per_gb": 0.20872,
            "hbm3_ci_source": "South Korea 2024--2025 hourly lifecycle CI",
            "system_dram_capacity_gb": 2048.0,
            "system_dram_technology_proxy": "10nm DDR4",
            "system_dram_embodied_carbon_g_per_gb": 65.0,
            "system_dram_electric_carbon_ref_g_per_gb": 35.74,
            "system_dram_ref_ci_gco2e_per_kwh": 417.06,
            "system_dram_eps_kwh_per_gb": 35.74 / 417.06,
            "system_dram_non_electric_kgco2e_per_gb": (65.0 - 35.74) / 1000.0,
            "dgx_h100_ssd_capacity_gb": 30720.0,
            "ssd_model": "Seagate Nytro 3530",
            "ssd_embodied_carbon_g_per_gb": 6.27,
            "ssd_energy_carbon_ref_g_per_gb": 4.25,
            "ssd_other_carbon_g_per_gb": 2.02,
            "auxiliary_system_overhead_fraction": 0.10,
        },
        "ci_distribution_sources": {
            "gpu": gpu_ci_stats,
            "hbm3": hbm3_ci_stats,
            "cpu_united_states": cpu_us_ci_stats,
            "cpu_ireland": cpu_ie_ci_stats,
            "dram": {
                "source": "data/memory_storage_manufacturing_ci_samples_2024_2025.csv",
                "technology": "Memory(DRAM)",
                "table1_region_weights": {
                    "US": 0.03,
                    "China": 0.18,
                    "Taiwan": 0.20,
                    "Korea": 0.52,
                    "Japan": 0.07,
                    "Europe": 0.0,
                    "Other": 0.0,
                },
                "combined_stats": summarize_numeric_samples(dram_ci),
            },
            "ssd": {
                "source": "data/memory_storage_manufacturing_ci_samples_2024_2025.csv",
                "technology": "Storage(NAND)",
                "table1_region_weights": {
                    "US": 0.03,
                    "China": 0.26,
                    "Taiwan": 0.04,
                    "Korea": 0.30,
                    "Japan": 0.30,
                    "Europe": 0.0,
                    "Other": 0.07,
                },
                "combined_stats": summarize_numeric_samples(nand_ci),
            },
        },
        "distribution_medians": {
            "gpu_taiwan_ci_gco2e_per_kwh": med_gpu_ci,
            "hbm3_korea_ci_gco2e_per_kwh": med_hbm3_ci,
            "cpu_us_ireland_equal_mix_ci_gco2e_per_kwh": med_cpu_ci,
            "cpu_us_ci_gco2e_per_kwh": med_cpu_us_ci,
            "cpu_ireland_ci_gco2e_per_kwh": med_cpu_ie_ci,
            "dram_ci_gco2e_per_kwh": med_dram_ci,
            "nand_ci_gco2e_per_kwh": med_nand_ci,
            "solar_median_ci_gco2e_per_kwh": med_solar_ci,
            "solar_mean_ci_gco2e_per_kwh": mean_solar_ci,
            "eps_5nm_kwh_per_cm2_weighted_median": med_eps_5nm,
            "yield_5nm_weighted_median": med_yield_5nm,
            "eps_10nm_kwh_per_cm2_weighted_median": med_eps_10nm,
            "yield_10nm_weighted_median": med_yield_10nm,
        },
    }

    llmspace_launch_components_t = {
        "Solar array": 0.59,
        "Battery": 0.51,
        "Radiative cooling": 2.41,
        "Computing system": 1.89,
        "Satellite bus and communication": 2.41,
    }
    eir_table6_launch_components_t: Dict[str, Optional[float]] = {
        "Solar array": 0.59,
        "Battery": 0.51,
        "Radiative cooling": None,
        "Computing system": 1.89,
        "Satellite bus and communication": 2.41,
    }
    llmspace_launch_t = sum(llmspace_launch_components_t.values())
    payload_mass_kg = t_to_kg(llmspace_launch_t) / constants["launch"][
        "falcon9_full_utilization_launch_intensity_kgco2e_per_kg"
    ]
    constants["launch"]["payload_mass_kg_from_llmspace_launch_allocation"] = payload_mass_kg
    component_payload_mass_kg = {
        component: t_to_kg(launch_t)
        / constants["launch"]["falcon9_full_utilization_launch_intensity_kgco2e_per_kg"]
        for component, launch_t in llmspace_launch_components_t.items()
    }
    launch_component_mass_rows = [
        {
            "component": component,
            "llmspace_cots_launch_tco2e": f"{llmspace_launch_components_t[component]:.9f}",
            "falcon9_full_utilization_launch_intensity_kgco2e_per_kg": (
                f"{constants['launch']['falcon9_full_utilization_launch_intensity_kgco2e_per_kg']:.9f}"
            ),
            "inferred_component_mass_kg": f"{component_payload_mass_kg[component]:.9f}",
        }
        for component in llmspace_launch_components_t
    ]
    constants["launch"]["llmspace_cots_launch_component_allocation_tco2e"] = (
        llmspace_launch_components_t
    )
    constants["launch"]["eir_table6_launch_component_allocation_tco2e"] = (
        eir_table6_launch_components_t
    )
    constants["launch"]["launch_component_mass_breakdown"] = (
        "data/evaluation_table3/launch_component_mass_breakdown.csv"
    )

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

    def detailed_compute_parts_kg(
        gpu_ci_value: float,
        gpu_eps_value: float,
        gpu_yield_value: float,
        cpu_ci_value: float,
        cpu_eps_value: float,
        cpu_yield_value: float,
        hbm3_ci_value: float,
        dram_ci_value: float,
        nand_ci_value: float,
    ) -> Dict[str, float]:
        c = constants["computing_detail_constants"]
        gpu = processor_part_kg(
            int(c["gpu_count"]),
            c["h100_die_area_cm2"],
            gpu_ci_value,
            gpu_eps_value,
            gpu_yield_value,
            c["gps_5nm_g_per_cm2"],
            c["mps_5nm_g_per_cm2"],
        )
        cpu = processor_part_kg(
            int(c["cpu_count"]),
            c["cpu_effective_die_area_cm2"],
            cpu_ci_value,
            cpu_eps_value,
            cpu_yield_value,
            c["gps_10nm_g_per_cm2"],
            c["mps_10nm_g_per_cm2"],
        )
        hbm3 = c["hbm3_capacity_gb"] * (
            hbm3_ci_value * c["hbm3_eps_over_bd_kwh_per_gb"] / 1000.0
            + c["hbm3_non_electric_kgco2e_per_gb"]
        )
        system_dram = c["system_dram_capacity_gb"] * (
            dram_ci_value * c["system_dram_eps_kwh_per_gb"] / 1000.0
            + c["system_dram_non_electric_kgco2e_per_gb"]
        )
        storage = c["dgx_h100_ssd_capacity_gb"] * (
            (
                c["ssd_energy_carbon_ref_g_per_gb"]
                * nand_ci_value
                / med_nand_ci
            )
            + c["ssd_other_carbon_g_per_gb"]
        ) / 1000.0
        memory = hbm3 + system_dram
        subtotal = gpu + cpu + memory + storage
        overhead = subtotal * c["auxiliary_system_overhead_fraction"]
        return {
            "gpu_kg": gpu,
            "cpu_kg": cpu,
            "hbm3_kg": hbm3,
            "system_dram_kg": system_dram,
            "memory_kg": memory,
            "storage_kg": storage,
            "auxiliary_overhead_kg": overhead,
            "total_kg": subtotal + overhead,
        }

    def baseline_compute_hardware_values() -> Dict[str, Dict[str, object]]:
        """Recompute deterministic computing-hardware baselines for Table 3."""
        c = constants["computing_detail_constants"]
        seconds_per_year = 365.0 * 24.0 * 3600.0

        llmspace_total_kg = constants["baseline_kg"][
            "llmspace_cots_computing_hw_kg"
        ]
        llmspace_cpa_gpu_kg = (
            c["gpu_count"] * c["h100_die_area_cm2"] * 3.0
        )
        llmspace_cpa_cpu_kg = (
            c["cpu_count"] * c["cpu_effective_die_area_cm2"] * 2.15
        )
        llmspace_cpa_hbm_kg = c["hbm3_capacity_gb"] * 1.8
        llmspace_cpa_dram_kg = c["system_dram_capacity_gb"] * 0.4
        llmspace_cpa_storage_kg = c["dgx_h100_ssd_capacity_gb"] * 0.018
        llmspace_cpa_subtotal_kg = (
            llmspace_cpa_gpu_kg
            + llmspace_cpa_cpu_kg
            + llmspace_cpa_hbm_kg
            + llmspace_cpa_dram_kg
            + llmspace_cpa_storage_kg
        )

        ne_server_energy_kwh = 3583.0
        ne_average_ci_gco2e_per_kwh = 271.0
        ne_total_kg = ne_server_energy_kwh * ne_average_ci_gco2e_per_kwh / 1000.0

        eir_processor_cpa_kg_per_cm2 = 0.250
        eir_gpu_kg = (
            c["gpu_count"] * c["h100_die_area_cm2"] * eir_processor_cpa_kg_per_cm2
        )
        eir_cpu_kg = (
            c["cpu_count"]
            * c["cpu_effective_die_area_cm2"]
            * eir_processor_cpa_kg_per_cm2
        )
        eir_dram_intensity_ugco2e_per_gb_s = 3.0
        eir_mission_years = 5.0
        eir_memory_kg_per_gb = (
            eir_dram_intensity_ugco2e_per_gb_s
            * seconds_per_year
            * eir_mission_years
            * 1e-9
        )
        eir_memory_capacity_gb = (
            c["hbm3_capacity_gb"] + c["system_dram_capacity_gb"]
        )
        eir_memory_kg = eir_memory_capacity_gb * eir_memory_kg_per_gb
        eir_ssd_kg_per_gb = 0.160
        eir_storage_kg = c["dgx_h100_ssd_capacity_gb"] * eir_ssd_kg_per_gb
        eir_total_kg = eir_gpu_kg + eir_cpu_kg + eir_memory_kg + eir_storage_kg

        return {
            "LLMSpace": {
                "method": "LLMSpace Table 6 COTS DGX H100 computing-HW value",
                "total_kgco2e": llmspace_total_kg,
                "total_tco2e": kg_to_t(llmspace_total_kg),
                "check_not_used_in_table": {
                    "method": "LLMSpace CPA constants applied directly to the DGX H100 component capacities",
                    "gpu_kgco2e": llmspace_cpa_gpu_kg,
                    "cpu_kgco2e": llmspace_cpa_cpu_kg,
                    "hbm_kgco2e": llmspace_cpa_hbm_kg,
                    "system_dram_kgco2e": llmspace_cpa_dram_kg,
                    "storage_kgco2e": llmspace_cpa_storage_kg,
                    "auxiliary_overhead_fraction": 0.10,
                    "total_kgco2e": llmspace_cpa_subtotal_kg * 1.10,
                    "total_tco2e": kg_to_t(llmspace_cpa_subtotal_kg * 1.10),
                },
            },
            "NE": {
                "method": "NE supplementary server manufacturing energy times average manufacturing CI",
                "server_manufacturing_energy_kwh": ne_server_energy_kwh,
                "average_ci_gco2e_per_kwh": ne_average_ci_gco2e_per_kwh,
                "total_kgco2e": ne_total_kg,
                "total_tco2e": kg_to_t(ne_total_kg),
            },
            "DirtyBits": {
                "method": "DirtyBits deterministic compute intensities mapped to the DGX H100 hardware capacities",
                "processor_cpa_kgco2e_per_cm2": eir_processor_cpa_kg_per_cm2,
                "gpu_kgco2e": eir_gpu_kg,
                "cpu_kgco2e": eir_cpu_kg,
                "dram_intensity_ugco2e_per_gb_s": eir_dram_intensity_ugco2e_per_gb_s,
                "mission_years": eir_mission_years,
                "memory_kgco2e_per_gb": eir_memory_kg_per_gb,
                "memory_capacity_gb": eir_memory_capacity_gb,
                "memory_kgco2e": eir_memory_kg,
                "ssd_kgco2e_per_gb": eir_ssd_kg_per_gb,
                "storage_kgco2e": eir_storage_kg,
                "total_kgco2e": eir_total_kg,
                "total_tco2e": kg_to_t(eir_total_kg),
            },
        }

    baseline_compute_hardware = baseline_compute_hardware_values()
    constants["computing_hardware_reconstruction_checks_not_used_as_baseline"] = (
        baseline_compute_hardware
    )

    samples: Dict[str, List[float]] = {
        "Total lifecycle embodied carbon": [],
        "Launch": [],
        "Re-entry": [],
        "Computing system": [],
        "Satellite bus and communication": [],
        "Solar array": [],
        "Battery": [],
        "Radiative cooling": [],
    }
    component_rows = [
        "Solar array",
        "Battery",
        "Radiative cooling",
        "Computing system",
        "Satellite bus and communication",
    ]
    component_accounting_samples: Dict[str, Dict[str, List[float]]] = {
        component: {"manu": [], "launch": [], "reentry": []}
        for component in component_rows + ["Total"]
    }
    computing_detail_samples: Dict[str, List[float]] = {
        "gpu_kg": [],
        "cpu_kg": [],
        "hbm3_kg": [],
        "system_dram_kg": [],
        "memory_kg": [],
        "storage_kg": [],
        "auxiliary_overhead_kg": [],
        "total_kg": [],
    }

    launch_intensity = constants["launch"][
        "falcon9_full_utilization_launch_intensity_kgco2e_per_kg"
    ]
    reentry_factor = constants["launch"]["reentry_factor_kgco2e_per_reentering_kg"]
    reentering_stage_mass_kg = constants["launch"][
        "falcon9_second_stage_fairing_reentry_mass_kg"
    ]
    reentry_intensity_full_util = (
        1.0
        + reentering_stage_mass_kg
        / constants["launch"]["falcon9_payload_capacity_kg"]
    ) * reentry_factor
    dirtybits_reentry_intensity = (
        (
            constants["launch"]["dirtybits_falcon9_payload_mass_kg"]
            + constants["launch"][
                "dirtybits_falcon9_second_stage_fairing_reentry_mass_kg"
            ]
        )
        / constants["launch"]["dirtybits_falcon9_payload_mass_kg"]
        * reentry_factor
    )
    constants["launch"][
        "dirtybits_falcon9_reentry_intensity_kgco2e_per_kg_payload"
    ] = dirtybits_reentry_intensity

    def reentry_intensity_for_utilization(utilization: float) -> float:
        delivered_payload_capacity_kg = (
            utilization * constants["launch"]["falcon9_payload_capacity_kg"]
        )
        return (
            1.0
            + reentering_stage_mass_kg / delivered_payload_capacity_kg
        ) * reentry_factor

    for _ in range(SAMPLE_COUNT):
        u = rng.choice(payload_utilization)
        reentry_intensity = reentry_intensity_for_utilization(u)
        launch_kg = payload_mass_kg * launch_intensity / u
        reentry_kg = payload_mass_kg * reentry_intensity

        compute_parts = detailed_compute_parts_kg(
            rng.choice(gpu_ci),
            rng.choices(eps_5nm_x, weights=eps_5nm_w, k=1)[0],
            rng.choices(yield_5nm_x, weights=yield_5nm_w, k=1)[0],
            rng.choice(cpu_ci),
            rng.choices(eps_10nm_x, weights=eps_10nm_w, k=1)[0],
            rng.choices(yield_10nm_x, weights=yield_10nm_w, k=1)[0],
            rng.choice(hbm3_ci),
            rng.choice(dram_ci),
            rng.choice(nand_ci),
        )
        computing_kg = compute_parts["total_kg"]
        for name in computing_detail_samples:
            computing_detail_samples[name].append(compute_parts[name])
        sampled_solar_ci = rng.choice(solar_ci_all)
        solar_mfg = constants["solar_array_mfg"]
        solar_kg = solar_mfg["baseline_mfg_kgco2e"] * (
            (1.0 - solar_mfg["electricity_share"])
            + solar_mfg["electricity_share"]
            * sampled_solar_ci
            / solar_mfg["reference_ci_gco2e_per_kwh"]
        )
        bus_kg = constants["spacecarbon_calibration_kg"][
            "satellite_bus_comm_mfg_kg"
        ]
        battery_kg = constants["spacecarbon_calibration_kg"]["battery_mfg_kg"]
        cooling_kg = constants["spacecarbon_calibration_kg"][
            "radiative_cooling_mfg_kg"
        ]
        component_manu_kg = {
            "Solar array": solar_kg,
            "Battery": battery_kg,
            "Radiative cooling": cooling_kg,
            "Computing system": computing_kg,
            "Satellite bus and communication": bus_kg,
        }
        for component in component_rows:
            component_accounting_samples[component]["manu"].append(
                kg_to_t(component_manu_kg[component])
            )
            component_accounting_samples[component]["launch"].append(
                kg_to_t(component_payload_mass_kg[component] * launch_intensity / u)
            )
            component_accounting_samples[component]["reentry"].append(
                kg_to_t(component_payload_mass_kg[component] * reentry_intensity)
            )
        component_accounting_samples["Total"]["manu"].append(
            kg_to_t(sum(component_manu_kg.values()))
        )
        component_accounting_samples["Total"]["launch"].append(kg_to_t(launch_kg))
        component_accounting_samples["Total"]["reentry"].append(kg_to_t(reentry_kg))
        total_kg = (
            launch_kg
            + reentry_kg
            + computing_kg
            + bus_kg
            + solar_kg
            + battery_kg
            + cooling_kg
        )

        samples["Total lifecycle embodied carbon"].append(kg_to_t(total_kg))
        samples["Launch"].append(kg_to_t(launch_kg))
        samples["Re-entry"].append(kg_to_t(reentry_kg))
        samples["Computing system"].append(kg_to_t(computing_kg))
        samples["Satellite bus and communication"].append(kg_to_t(bus_kg))
        samples["Solar array"].append(kg_to_t(solar_kg))
        samples["Battery"].append(kg_to_t(battery_kg))
        samples["Radiative cooling"].append(kg_to_t(cooling_kg))

    sc_percentiles = {row: percentiles(vals) for row, vals in samples.items()}
    component_accounting_percentiles = {
        component: {
            category: percentiles(values)
            for category, values in category_samples.items()
        }
        for component, category_samples in component_accounting_samples.items()
    }
    component_lifecycle_samples = {
        component: [
            manu + launch + reentry
            for manu, launch, reentry in zip(
                component_accounting_samples[component]["manu"],
                component_accounting_samples[component]["launch"],
                component_accounting_samples[component]["reentry"],
            )
        ]
        for component in component_rows + ["Total"]
    }
    component_lifecycle_percentiles = {
        component: percentiles(values)
        for component, values in component_lifecycle_samples.items()
    }
    max_total_error = max(
        abs(component_total - system_total)
        for component_total, system_total in zip(
            component_lifecycle_samples["Total"],
            samples["Total lifecycle embodied carbon"],
        )
    )
    if max_total_error > 1e-12:
        raise AssertionError(
            "Component lifecycle samples do not reproduce the system total: "
            f"maximum error={max_total_error}"
        )

    table6_component_baselines: Dict[
        str, Dict[str, Dict[str, Optional[float]]]
    ] = {
        "LLMSpace": {
            "Solar array": {"manu": 3.25, "launch": 0.59, "reentry": None},
            "Battery": {"manu": 0.63, "launch": 0.51, "reentry": None},
            "Radiative cooling": {"manu": 2.29, "launch": 2.41, "reentry": None},
            "Computing system": {"manu": 0.96, "launch": 1.89, "reentry": None},
            "Satellite bus and communication": {
                "manu": 1.63,
                "launch": 2.41,
                "reentry": None,
            },
        },
        "NE": {
            "Solar array": {"manu": None, "launch": None, "reentry": None},
            "Battery": {"manu": None, "launch": None, "reentry": None},
            "Radiative cooling": {"manu": 2.29, "launch": 2.41, "reentry": None},
            "Computing system": {"manu": 0.96, "launch": 1.89, "reentry": None},
            "Satellite bus and communication": {
                "manu": 2.94,
                "launch": 2.41,
                "reentry": None,
            },
        },
        "DirtyBits": {
            "Solar array": {"manu": 3.25, "launch": 0.59, "reentry": None},
            "Battery": {"manu": 0.63, "launch": 0.51, "reentry": None},
            "Radiative cooling": {"manu": None, "launch": None, "reentry": None},
            "Computing system": {"manu": 0.96, "launch": 1.89, "reentry": None},
            "Satellite bus and communication": {
                "manu": 1.63,
                "launch": 2.41,
                "reentry": None,
            },
        },
    }
    table6_total_lifecycle_t = {
        "LLMSpace": 16.57,
        "NE": 12.90,
        "DirtyBits": 11.87,
    }
    eir_dirtybits_reentry_components_t: Dict[str, Optional[float]] = {
        "Solar array": kg_to_t(
            component_payload_mass_kg["Solar array"] * dirtybits_reentry_intensity
        ),
        "Battery": kg_to_t(
            component_payload_mass_kg["Battery"] * dirtybits_reentry_intensity
        ),
        "Radiative cooling": None,
        "Computing system": kg_to_t(
            component_payload_mass_kg["Computing system"]
            * dirtybits_reentry_intensity
        ),
        "Satellite bus and communication": kg_to_t(
            component_payload_mass_kg["Satellite bus and communication"]
            * dirtybits_reentry_intensity
        ),
    }
    for component, reentry_tco2e in eir_dirtybits_reentry_components_t.items():
        table6_component_baselines["DirtyBits"][component]["reentry"] = reentry_tco2e
    constants["launch"]["eir_dirtybits_reentry_component_allocation_tco2e"] = (
        eir_dirtybits_reentry_components_t
    )
    constants["baseline_table6_cots_component_values_tco2e"] = (
        table6_component_baselines
    )
    constants["baseline_table6_cots_total_lifecycle_tco2e"] = (
        table6_total_lifecycle_t
    )
    constants["baseline_table6_cots_reentry_policy"] = (
        "LLMSpace and NE re-entry are not reported in LLMSpace Table 6 COTS; "
        "DirtyBits re-entry is completed with the DirtyBits Falcon-9 re-entry intensity."
    )
    table6_baseline_rows: Dict[str, Dict[str, Optional[float]]] = {}
    for baseline, component_map in table6_component_baselines.items():
        table6_baseline_rows[baseline] = {
            "Total lifecycle embodied carbon": table6_total_lifecycle_t[baseline],
            "Launch": sum_present(
                component_map[component]["launch"] for component in component_rows
            ),
            "Re-entry": None,
            "Computing system": component_map["Computing system"]["manu"],
            "Satellite bus and communication": component_map[
                "Satellite bus and communication"
            ]["manu"],
            "Solar array": component_map["Solar array"]["manu"],
            "Battery": component_map["Battery"]["manu"],
            "Radiative cooling": component_map["Radiative cooling"]["manu"],
        }

    baselines: Dict[str, Dict[str, Optional[float]]] = {
        baseline: dict(rows) for baseline, rows in table6_baseline_rows.items()
    }
    component_baselines: Dict[str, Dict[str, Dict[str, Optional[float]]]] = {
        baseline: {component: dict(values) for component, values in component_map.items()}
        for baseline, component_map in table6_component_baselines.items()
    }
    for baseline, component_map in component_baselines.items():
        component_map["Total"] = {
            category: sum_present(
                component_map[component][category] for component in component_rows
            )
            for category in ("manu", "launch", "reentry")
        }

    rows = list(samples.keys())
    csv_rows: List[Dict[str, str]] = []
    latex_lines: List[str] = []
    for row in rows:
        qs = sc_percentiles[row]
        csv_row = {
            "carbon_source": row,
        }
        for p in PERCENTILES:
            csv_row[f"spacecarbon_{percentile_key(p)}_tco2e"] = fmt_value(qs[p])
        for baseline in ("LLMSpace", "NE", "DirtyBits"):
            value = baselines[baseline][row]
            csv_row[f"{baseline}_value_tco2e"] = fmt_value(value)
            csv_row[f"{baseline}_delta_tuple_percent"] = fmt_delta_tuple(value, qs)
        csv_rows.append(csv_row)
        spacecarbon_cells = " & ".join(fmt_value(qs[p]) for p in PERCENTILES)
        latex_lines.append(
            f"{row}\n"
            f"& {spacecarbon_cells} "
            f"& {fmt_value(baselines['LLMSpace'][row])} & {fmt_delta_tuple(baselines['LLMSpace'][row], qs)} "
            f"& {fmt_value(baselines['NE'][row])} & {fmt_delta_tuple(baselines['NE'][row], qs)} "
            f"& {fmt_value(baselines['DirtyBits'][row])} & {fmt_delta_tuple(baselines['DirtyBits'][row], qs)} \\\\"
        )

    component_display_labels = {
        "Solar array": "Solar array",
        "Battery": "Battery",
        "Radiative cooling": "Cooling",
        "Computing system": "Computing HW",
        "Satellite bus and communication": "Bus+comm.",
        "Total": "Total",
    }
    component_table_rows = component_rows + ["Total"]
    component_csv_rows: List[Dict[str, str]] = []
    component_latex_lines: List[str] = []
    component_percentile_csv_rows: List[Dict[str, str]] = []
    component_percentile_latex_lines: List[str] = []
    category_display_labels = {
        "manu": "Manu.",
        "launch": "Launch",
        "reentry": "Re-ent.",
    }
    for component_index, component in enumerate(component_table_rows):
        row: Dict[str, str] = {
            "component": component,
        }
        latex_cells = [
            (
                f"\\textbf{{{component_display_labels[component]}}}"
                if component == "Total"
                else component_display_labels[component]
            )
        ]
        for category in ("manu", "launch", "reentry"):
            qs = component_accounting_percentiles[component][category]
            for p in PERCENTILES:
                row[
                    f"spacecarbon_{category}_{percentile_key(p)}_tco2e"
                ] = f"{qs[p]:.9f}"
            row[f"spacecarbon_{category}_median_p5_p95_tco2e"] = fmt_interval(qs)
            latex_cells.append(fmt_latex_interval(qs))
        for baseline in ("LLMSpace", "NE", "DirtyBits"):
            for category in ("manu", "launch", "reentry"):
                value = component_baselines[baseline][component][category]
                row[f"{baseline}_{category}_tco2e"] = (
                    "" if value is None else f"{value:.9f}"
                )
                latex_cells.append(fmt_value(value))
        component_csv_rows.append(row)
        line = " & ".join(latex_cells) + " \\\\"
        component_latex_lines.append(line)
        for category_index, category in enumerate(("manu", "launch", "reentry")):
            qs = component_accounting_percentiles[component][category]
            percentile_row = {
                "component": component,
                "carbon_item": category_display_labels[category],
                "spacecarbon_deterministic": (
                    "yes" if is_deterministic_percentile_row(qs) else "no"
                ),
            }
            for p in PERCENTILES:
                percentile_row[f"spacecarbon_{percentile_key(p)}_tco2e"] = (
                    f"{qs[p]:.9f}"
                )
            component_label = (
                f"\\textbf{{{component_display_labels[component]}}}"
                if component == "Total"
                else component_display_labels[component]
            )
            percentile_latex_cells = [
                f"\\multirow{{3}}{{*}}{{{component_label}}}"
                if category_index == 0
                else "\\multicolumn{1}{c|}{}",
                category_display_labels[category],
            ]
            percentile_latex_cells.extend(fmt_spacecarbon_latex_cells(qs))
            for baseline in ("LLMSpace", "NE", "DirtyBits"):
                value = component_baselines[baseline][component][category]
                percentile_row[f"{baseline}_tco2e"] = (
                    "" if value is None else f"{value:.9f}"
                )
                percentile_latex_cells.append(fmt_value(value))
            component_percentile_csv_rows.append(percentile_row)
            line_end = (
                " \\\\[-1.2ex]"
                if (
                    component_index == len(component_table_rows) - 1
                    and category_index == 2
                )
                else " \\\\"
            )
            component_percentile_latex_lines.append(
                " & ".join(percentile_latex_cells) + line_end
            )
        if component_index < len(component_table_rows) - 1:
            component_percentile_latex_lines.append("\\hline")
    component_percentile_latex_lines.append(
        "\\multicolumn{10}{@{}c@{}}{\\leavevmode\\leaders\\hrule height 0.8pt\\hfill\\kern0pt}"
    )
    component_latex_lines.append("\\bottomrule")

    write_csv(OUT / "table3_legacy_values.csv", csv_rows)
    write_csv(OUT / "table3_values.csv", component_csv_rows)
    write_csv(
        OUT / "table3_component_percentile_values.csv",
        component_percentile_csv_rows,
    )
    lifecycle_percentile_rows = []
    for component in component_rows + ["Total"]:
        qs = component_lifecycle_percentiles[component]
        lifecycle_percentile_rows.append(
            {
                "component": component,
                **{
                    f"spacecarbon_{percentile_key(p)}_tco2e": f"{qs[p]:.9f}"
                    for p in PERCENTILES
                },
            }
        )
    write_csv(
        OUT / "component_lifecycle_percentile_values.csv",
        lifecycle_percentile_rows,
    )
    write_csv(
        OUT / "launch_payload_utilization_data_used.csv",
        payload_utilization_used_rows,
    )
    write_csv(
        OUT / "launch_component_mass_breakdown.csv",
        launch_component_mass_rows,
    )
    with (OUT / "table3_legacy_rows.tex").open("w") as f:
        f.write("\n".join(latex_lines))
        f.write("\n")
    with (OUT / "table3_rows.tex").open("w") as f:
        f.write("\n".join(component_latex_lines))
        f.write("\n")
    with (OUT / "table3_component_percentile_rows.tex").open("w") as f:
        f.write("\n".join(component_percentile_latex_lines))
        f.write("\n")
    with (OUT / "deterministic_values.json").open("w") as f:
        json.dump(
            constants
            | {
                "baselines_tco2e": baselines,
                "component_baselines_tco2e": component_baselines,
            },
            f,
            indent=2,
        )

    computing_qs_kg = percentiles(computing_detail_samples["total_kg"])
    computing_qs_t = {p: kg_to_t(v) for p, v in computing_qs_kg.items()}
    computing_delta_by_baseline: Dict[str, Dict[int, float]] = {}
    for baseline in ("LLMSpace", "NE", "DirtyBits"):
        computing_baseline_t = baselines[baseline]["Computing system"]
        if computing_baseline_t is None:
            raise ValueError("Computing-system baseline is required for calculation log")
        computing_delta_by_baseline[baseline] = {
            p: (computing_baseline_t - computing_qs_t[p])
            / computing_qs_t[p]
            * 100.0
            for p in PERCENTILES
        }
    median_parts = detailed_compute_parts_kg(
        med_gpu_ci,
        med_eps_5nm,
        med_yield_5nm,
        med_cpu_ci,
        med_eps_10nm,
        med_yield_10nm,
        med_hbm3_ci,
        med_dram_ci,
        med_nand_ci,
    )
    detail_percentiles = {
        name: percentiles(values)
        for name, values in computing_detail_samples.items()
    }
    launch_qs = sc_percentiles["Launch"]
    launch_row = csv_rows[rows.index("Launch")]
    launch_calculation_md = [
        "# Table 3 Launch Calculation",
        "",
        "This note records the data and calculation used for the `Launch` row in Table 3.",
        "",
        "## Inputs",
        "",
        f"- Source data: data/falcon9_payload_utilization_leo_percent.csv",
        f"- Data used after year filter: data/evaluation_table3/launch_payload_utilization_data_used.csv",
        f"- Filter: Launch_Date year >= {PAYLOAD_UTILIZATION_MIN_YEAR}",
        f"- Used launch records: {int(payload_utilization_stats['sample_count'])}",
        f"- Monte Carlo samples: {SAMPLE_COUNT}",
        f"- Random seed: {SEED}",
        f"- Payload mass inferred from LLMSpace launch allocation: {payload_mass_kg:.9f} kg",
        f"- Falcon 9 full-utilization launch intensity: {launch_intensity:.9f} kgCO2e/kg payload",
        "- Baseline launch values: LLMSpace Table 6 COTS experimental values from the provided figure",
        "",
        "## Formula",
        "",
        "```text",
        "payload_mass_kg = LLMSpace_launch_tCO2e * 1000 / Falcon9_full_utilization_launch_intensity",
        "OrbitalCarbon_launch_tCO2e = payload_mass_kg * Falcon9_full_utilization_launch_intensity / sampled_payload_utilization / 1000",
        "Baseline_launch_tCO2e = reported LLMSpace Table 6 COTS launch value for each baseline column",
        "Delta_percent = (baseline_tCO2e - OrbitalCarbon_percentile_tCO2e) / OrbitalCarbon_percentile_tCO2e * 100",
        "```",
        "",
        "## Payload Utilization Data Summary",
        "",
        "| Statistic | Value |",
        "|---|---:|",
        f"| 5th | {payload_utilization_stats['utilization_p5']:.9f} |",
        f"| 20th | {payload_utilization_stats['utilization_p20']:.9f} |",
        f"| median | {payload_utilization_stats['utilization_median']:.9f} |",
        f"| 80th | {payload_utilization_stats['utilization_p80']:.9f} |",
        f"| 95th | {payload_utilization_stats['utilization_p95']:.9f} |",
        "",
        "## Component Mass Breakdown",
        "",
        "| Component | LLMSpace COTS launch (tCO2e) | Inferred mass (kg) |",
        "|---|---:|---:|",
    ]
    for row in launch_component_mass_rows:
        launch_calculation_md.append(
            f"| {row['component']} | "
            f"{float(row['llmspace_cots_launch_tco2e']):.2f} | "
            f"{float(row['inferred_component_mass_kg']):.9f} |"
        )
    launch_calculation_md.extend(
        [
            f"| Total | {llmspace_launch_t:.2f} | {payload_mass_kg:.9f} |",
            "",
        "## Recomputed Table 3 Launch Row",
        "",
        "| Column | Value |",
        "|---|---:|",
        *[
            f"| OrbitalCarbon {PERCENTILE_LABELS[p]} (tCO2e) | "
            f"{launch_qs[p]:.9f} |"
            for p in PERCENTILES
        ],
        f"| LLMSpace value (tCO2e) | {baselines['LLMSpace']['Launch']:.9f} |",
        f"| LLMSpace delta tuple | {launch_row['LLMSpace_delta_tuple_percent']} |",
        f"| NE value (tCO2e) | {baselines['NE']['Launch']:.9f} |",
        f"| NE delta tuple | {launch_row['NE_delta_tuple_percent']} |",
        f"| DirtyBits value (tCO2e) | {baselines['DirtyBits']['Launch']:.9f} |",
        f"| DirtyBits delta tuple | {launch_row['DirtyBits_delta_tuple_percent']} |",
        "",
        "## LaTeX Row",
        "",
        "```tex",
        latex_lines[rows.index("Launch")],
        "```",
        "",
        ]
    )
    (OUT / "launch_calculation.md").write_text("\n".join(launch_calculation_md))

    calculation_md = [
        "# Table 3 Computing System Calculation",
        "",
        "This note records the calculation process for the `Computing system` row in Table 3.",
        "",
        "## Baseline Interpretation",
        "",
        "- Configuration: Starlink-V1-class satellite with an NVIDIA DGX H100-class COTS node and Falcon-9 launch, following LLMSpace Table 6.",
        "- Table 3 reports the manufacturing carbon of the computing hardware in the `Computing system` row; launch and re-entry allocation are reported in separate rows.",
        "- LLMSpace uses the COTS DGX H100 `computing HW` manufacturing carbon reported in LLMSpace Table 6.",
        "- NE and DirtyBits baseline columns use the LLMSpace Table 6 COTS experimental values shown in the provided figure.",
        "",
        "## OrbitalCarbon Formula",
        "",
        "GPU, CPU, HBM3, system DRAM, and storage are modeled separately, then a 10% auxiliary system overhead is applied:",
        "",
        "```text",
        "gpu_kg         = N_gpu * A_h100 / yield_5nm * (CI_TW * EPS_5nm / 1000 + (GPS_5nm + MPS_5nm) / 1000)",
        "cpu_kg         = N_cpu * A_cpu / yield_10nm * (CI_US_IE * EPS_10nm / 1000 + (GPS_10nm + MPS_10nm) / 1000)",
        "hbm3_kg        = C_hbm3 * (CI_KR * EPS_hbm3_per_GB / 1000 + alpha_hbm3)",
        "system_dram_kg = C_dram * (CI_dram_table1 * EPS_ddr4_per_GB / 1000 + alpha_ddr4)",
        "storage_kg     = C_ssd * (EPG_nytro3530 * CI_nand_table1 / median_CI_nand + alpha_nytro3530) / 1000",
        "computing_kg   = (gpu_kg + cpu_kg + hbm3_kg + system_dram_kg + storage_kg) * (1 + overhead_fraction)",
        "```",
        "",
        "No residual calibration is applied in this recomputation; baseline values are used only for Table 3 comparison and delta columns.",
        "",
        "## Inputs",
        "",
        f"- Monte Carlo samples: {SAMPLE_COUNT}",
        f"- Random seed: {SEED}",
        f"- GPU count: {constants['computing_detail_constants']['gpu_count']}",
        f"- H100 die area: {constants['computing_detail_constants']['h100_die_area_cm2']:.2f} cm2",
        f"- CPU count: {constants['computing_detail_constants']['cpu_count']}",
        f"- CPU effective die area: {constants['computing_detail_constants']['cpu_effective_die_area_cm2']:.2f} cm2",
        f"- HBM3 capacity: {constants['computing_detail_constants']['hbm3_capacity_gb']:.0f} GB",
        f"- System DRAM capacity: {constants['computing_detail_constants']['system_dram_capacity_gb']:.0f} GB",
        f"- SSD capacity: {constants['computing_detail_constants']['dgx_h100_ssd_capacity_gb']:.0f} GB",
        f"- GPU manufacturing CI source: Taiwan 2024--2025 hourly lifecycle CI; median {med_gpu_ci:.6f} gCO2e/kWh",
        f"- HBM3 manufacturing CI source: South Korea 2024--2025 hourly lifecycle CI; median {med_hbm3_ci:.6f} gCO2e/kWh",
        f"- CPU manufacturing CI source: United States/Ireland 50/50 2024--2025 hourly lifecycle CI; median {med_cpu_ci:.6f} gCO2e/kWh",
        f"- DRAM manufacturing CI source: Table 1 Memory(DRAM) region mixture; median {med_dram_ci:.6f} gCO2e/kWh",
        f"- NAND manufacturing CI source: Table 1 Storage(NAND) region mixture; median {med_nand_ci:.6f} gCO2e/kWh",
        f"- 5nm EPS weighted median: {med_eps_5nm:.6f} kWh/cm2",
        f"- 5nm yield weighted median: {med_yield_5nm:.6f}",
        f"- 10nm EPS weighted median: {med_eps_10nm:.6f} kWh/cm2",
        f"- 10nm yield weighted median: {med_yield_10nm:.6f}",
        "",
        "## Deterministic Inputs",
        "",
        "| Input | Value |",
        "|---|---:|",
        f"| GPU count | {constants['computing_detail_constants']['gpu_count']} |",
        f"| H100 die area (cm2) | {constants['computing_detail_constants']['h100_die_area_cm2']:.6f} |",
        f"| 5nm GPS (g/cm2) | {constants['computing_detail_constants']['gps_5nm_g_per_cm2']:.6f} |",
        f"| 5nm MPS (g/cm2) | {constants['computing_detail_constants']['mps_5nm_g_per_cm2']:.6f} |",
        f"| CPU count | {constants['computing_detail_constants']['cpu_count']} |",
        f"| CPU effective die area (cm2) | {constants['computing_detail_constants']['cpu_effective_die_area_cm2']:.6f} |",
        f"| 10nm GPS (g/cm2) | {constants['computing_detail_constants']['gps_10nm_g_per_cm2']:.6f} |",
        f"| 10nm MPS (g/cm2) | {constants['computing_detail_constants']['mps_10nm_g_per_cm2']:.6f} |",
        f"| HBM3 capacity (GB) | {constants['computing_detail_constants']['hbm3_capacity_gb']:.6f} |",
        f"| HBM3 EPS/BD (kWh/GB) | {constants['computing_detail_constants']['hbm3_eps_over_bd_kwh_per_gb']:.6f} |",
        f"| HBM3 non-electric carbon (kgCO2e/GB) | {constants['computing_detail_constants']['hbm3_non_electric_kgco2e_per_gb']:.6f} |",
        f"| System DRAM capacity (GB) | {constants['computing_detail_constants']['system_dram_capacity_gb']:.6f} |",
        f"| DDR4 embodied carbon (g/GB) | {constants['computing_detail_constants']['system_dram_embodied_carbon_g_per_gb']:.6f} |",
        f"| DDR4 electric carbon reference (g/GB) | {constants['computing_detail_constants']['system_dram_electric_carbon_ref_g_per_gb']:.6f} |",
        f"| DDR4 reference CI (gCO2e/kWh) | {constants['computing_detail_constants']['system_dram_ref_ci_gco2e_per_kwh']:.6f} |",
        f"| DDR4 EPS (kWh/GB) | {constants['computing_detail_constants']['system_dram_eps_kwh_per_gb']:.9f} |",
        f"| DDR4 non-electric carbon (kgCO2e/GB) | {constants['computing_detail_constants']['system_dram_non_electric_kgco2e_per_gb']:.9f} |",
        f"| SSD model embodied-carbon row | {constants['computing_detail_constants']['ssd_model']} |",
        f"| SSD capacity (GB) | {constants['computing_detail_constants']['dgx_h100_ssd_capacity_gb']:.6f} |",
        f"| SSD embodied carbon (g/GB) | {constants['computing_detail_constants']['ssd_embodied_carbon_g_per_gb']:.6f} |",
        f"| SSD energy-carbon reference (g/GB) | {constants['computing_detail_constants']['ssd_energy_carbon_ref_g_per_gb']:.6f} |",
        f"| SSD other carbon (g/GB) | {constants['computing_detail_constants']['ssd_other_carbon_g_per_gb']:.6f} |",
        f"| Auxiliary system overhead fraction | {constants['computing_detail_constants']['auxiliary_system_overhead_fraction']:.6f} |",
        "",
        "## Baseline Computing-Hardware Values",
        "",
        "Baseline computing-hardware values follow the LLMSpace Table 6 COTS experimental table in the provided figure.",
        "",
        "| Baseline | Formula / source | kgCO2e | tCO2e |",
        "|---|---|---:|---:|",
        (
            "| LLMSpace | Table 6 COTS DGX H100 `computing HW` | "
            "960.000000 | 0.960000000 |"
        ),
        (
            "| NE | Table 6 COTS `computing HW` experimental value | "
            "960.000000 | 0.960000000 |"
        ),
        (
            "| DirtyBits | Table 6 COTS `computing HW` experimental value | "
            "960.000000 | 0.960000000 |"
        ),
        "",
        "### LLMSpace CPA Reconstruction Check",
        "",
        "LLMSpace Table 6 directly reports the COTS DGX H100 computing-hardware value used above. For auditing only, applying the LLMSpace component CPA constants directly to the same hardware capacities gives:",
        "",
        "| Term | kgCO2e |",
        "|---|---:|",
        f"| GPU | {baseline_compute_hardware['LLMSpace']['check_not_used_in_table']['gpu_kgco2e']:.6f} |",
        f"| CPU | {baseline_compute_hardware['LLMSpace']['check_not_used_in_table']['cpu_kgco2e']:.6f} |",
        f"| HBM | {baseline_compute_hardware['LLMSpace']['check_not_used_in_table']['hbm_kgco2e']:.6f} |",
        f"| System DRAM | {baseline_compute_hardware['LLMSpace']['check_not_used_in_table']['system_dram_kgco2e']:.6f} |",
        f"| Storage | {baseline_compute_hardware['LLMSpace']['check_not_used_in_table']['storage_kgco2e']:.6f} |",
        f"| Total with 10% auxiliary overhead | {baseline_compute_hardware['LLMSpace']['check_not_used_in_table']['total_kgco2e']:.6f} |",
        "",
        "## Distribution Sources",
        "",
        "The probability-distribution samples are not embedded in this note. The source files and deterministic mixture weights are:",
        "",
        f"- GPU CI: Taiwan hourly lifecycle CI files, {', '.join(constants['ci_distribution_sources']['gpu']['source_files'])}",
        f"- HBM3 CI: South Korea hourly lifecycle CI files, {', '.join(constants['ci_distribution_sources']['hbm3']['source_files'])}",
        f"- CPU CI: United States hourly lifecycle CI files, {', '.join(constants['ci_distribution_sources']['cpu_united_states']['source_files'])}; Ireland hourly lifecycle CI files, {', '.join(constants['ci_distribution_sources']['cpu_ireland']['source_files'])}; mixture weights 50%/50%.",
        "- DRAM CI: `data/memory_storage_manufacturing_ci_samples_2024_2025.csv`, `Memory(DRAM)` with Table 1 weights US 3%, China 18%, Taiwan 20%, Korea 52%, Japan 7%.",
        "- SSD/NAND CI: `data/memory_storage_manufacturing_ci_samples_2024_2025.csv`, `Storage(NAND)` with Table 1 weights US 3%, China 26%, Taiwan 4%, Korea 30%, Japan 30%, Other 7%.",
        "- EPS/yield: `data/eps_kde_figure2_style.csv` and `data/yield_kde_figure2_style.csv`; GPU uses 5nm distributions, CPU uses 10nm distributions.",
        "",
        "## Median Breakdown",
        "",
        "| Term | kgCO2e |",
        "|---|---:|",
        f"| GPU | {median_parts['gpu_kg']:.6f} |",
        f"| CPU | {median_parts['cpu_kg']:.6f} |",
        f"| HBM3 | {median_parts['hbm3_kg']:.6f} |",
        f"| System DRAM | {median_parts['system_dram_kg']:.6f} |",
        f"| Memory total | {median_parts['memory_kg']:.6f} |",
        f"| Storage | {median_parts['storage_kg']:.6f} |",
        f"| Auxiliary overhead | {median_parts['auxiliary_overhead_kg']:.6f} |",
        f"| Computing total | {median_parts['total_kg']:.6f} |",
        "",
        "## Monte Carlo Percentiles",
        "",
        "| " + " | ".join(percentile_markdown_header("Term")) + " |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name in (
        "gpu_kg",
        "cpu_kg",
        "hbm3_kg",
        "system_dram_kg",
        "memory_kg",
        "storage_kg",
        "auxiliary_overhead_kg",
        "total_kg",
    ):
        qs = detail_percentiles[name]
        calculation_md.append(
            f"| {name} | "
            + " | ".join(f"{qs[p]:.6f}" for p in PERCENTILES)
            + " |"
        )
    calculation_md.extend(
        [
            "",
            "## Table Row Values",
            "",
            "| " + " | ".join(percentile_markdown_header("Field")) + " |",
            "|---|---:|---:|---:|---:|---:|",
            "| OrbitalCarbon computing system (tCO2e) | "
            + " | ".join(f"{computing_qs_t[p]:.9f}" for p in PERCENTILES)
            + " |",
            "| Rounded for Table 3 | "
            + " | ".join(fmt_value(computing_qs_t[p]) for p in PERCENTILES)
            + " |",
        ]
    )
    for baseline in ("LLMSpace", "NE", "DirtyBits"):
        calculation_md.extend(
            [
                f"| {baseline} delta (%) | "
                + " | ".join(
                    f"{computing_delta_by_baseline[baseline][p]:.9f}"
                    for p in PERCENTILES
                )
                + " |",
                f"| {baseline} rounded delta tuple (%) | "
                + " | ".join(
                    f"{computing_delta_by_baseline[baseline][p]:.1f}"
                    for p in PERCENTILES
                )
                + " |",
            ]
        )
    calculation_md.extend(
        [
            "",
            "Therefore the Table 3 `Computing system` row is:",
            "",
            "```text",
            latex_lines[rows.index("Computing system")],
            "```",
            "",
        ]
    )
    (OUT / "computing_system_calculation.md").write_text(
        "\n".join(calculation_md)
    )

    deterministic_md = [
        "# Evaluation Table 3 Deterministic Values",
        "",
        "All values below are deterministic constants used by `scripts/compute_evaluation_table.py`. Probability-distribution sample vectors are not embedded here; their source files and summary statistics are recorded in `computing_system_calculation.md` and `deterministic_values.json`.",
        "",
        "## System Configuration",
        "",
        f"- Satellite platform: {constants['system']['satellite_class']}",
        f"- Compute node: {constants['system']['compute_node']}",
        "- Radiation-hardened hardware: excluded",
        "- Baseline frame: LLMSpace Table 6 COTS configuration",
        "",
        "## Launch and Re-entry",
        "",
        f"- Falcon 9 payload capacity: {constants['launch']['falcon9_payload_capacity_kg']:.0f} kg",
        f"- Full-utilization launch intensity: {launch_intensity:.2f} kgCO2e/kg",
        f"- Falcon 9 second-stage + fairing re-entry mass: {constants['launch']['falcon9_second_stage_fairing_reentry_mass_kg']:.0f} kg",
        f"- Re-entry factor: {constants['launch']['reentry_factor_kgco2e_per_reentering_kg']:.1f} kgCO2e/kg",
        f"- Full-utilization re-entry intensity with payload burn-up: {reentry_intensity_full_util:.2f} kgCO2e/kg payload",
        f"- DirtyBits Falcon 9 re-entry intensity used for DirtyBits: {dirtybits_reentry_intensity:.2f} kgCO2e/kg payload",
        "- Baseline launch values are taken directly from the LLMSpace Table 6 COTS experiment rather than recomputed with DirtyBits factors.",
        "- LLMSpace and NE baseline re-entry values are not reported in LLMSpace Table 6 COTS and are shown as dashes.",
        "- DirtyBits baseline re-entry values are completed with the DirtyBits Falcon 9 re-entry intensity.",
        f"- Payload mass inferred from LLMSpace COTS launch allocation: {payload_mass_kg:.2f} kg",
        "- Baseline component entries in the expanded table use only the manufacturing and launch values reported in LLMSpace Table 6 COTS.",
        f"- Payload utilization source: data/falcon9_payload_utilization_leo_percent.csv",
        f"- Payload utilization data used: data/evaluation_table3/launch_payload_utilization_data_used.csv",
        f"- Launch component mass breakdown: data/evaluation_table3/launch_component_mass_breakdown.csv",
        f"- Payload utilization filter: Launch_Date year >= {PAYLOAD_UTILIZATION_MIN_YEAR}",
        f"- Payload utilization sample count after year filter: {int(payload_utilization_stats['sample_count'])}",
        "- Payload utilization uncertainty: empirical resampling with replacement, used only to sample OrbitalCarbon launch/re-entry uncertainty.",
        (
            "- Payload utilization distribution for used records "
            f"(5th/20th/median/80th/95th): "
            f"{payload_utilization_stats['utilization_p5']:.4f}/"
            f"{payload_utilization_stats['utilization_p20']:.4f}/"
            f"{payload_utilization_stats['utilization_median']:.4f}/"
            f"{payload_utilization_stats['utilization_p80']:.4f}/"
            f"{payload_utilization_stats['utilization_p95']:.4f}"
        ),
        "",
        "## Baseline Computing Values",
        "",
        f"- LLMSpace computing hardware: {baseline_compute_hardware['LLMSpace']['total_kgco2e']:.2f} kgCO2e ({baseline_compute_hardware['LLMSpace']['total_tco2e']:.6f} tCO2e), from LLMSpace Table 6 COTS DGX H100 computing-HW.",
        "- NE computing hardware: 960.00 kgCO2e (0.960000 tCO2e), from LLMSpace Table 6 COTS `computing HW`.",
        "- DirtyBits computing hardware: 960.00 kgCO2e (0.960000 tCO2e), from LLMSpace Table 6 COTS `computing HW`.",
        "- These baseline values are used only for Table 3 comparison and delta columns; they are not used as OrbitalCarbon residual calibration.",
        "",
        "## OrbitalCarbon Manufacturing Constants",
        "",
        f"- Solar-array aggregate manufacturing baseline: {constants['solar_array_mfg']['baseline_mfg_kgco2e']:.0f} kgCO2e",
        f"- Solar-array electricity-share parameter: {constants['solar_array_mfg']['electricity_share']:.3f}",
        f"- Solar-array reference manufacturing CI: {constants['solar_array_mfg']['reference_ci_gco2e_per_kwh']:.6f} gCO2e/kWh ({constants['solar_array_mfg']['reference_ci_statistic']})",
        "- Solar-array manufacturing formula: baseline * ((1 - electricity_share) + electricity_share * sampled_CI / reference_CI)",
        f"- Battery manufacturing: 630 kgCO2e",
        f"- Radiative-cooling manufacturing: 2290 kgCO2e",
        f"- Satellite bus and communication manufacturing: 1630 kgCO2e",
        "",
        "## Computing Detail Constants",
        "",
        f"- GPU count: {constants['computing_detail_constants']['gpu_count']}",
        f"- H100 die area: {constants['computing_detail_constants']['h100_die_area_cm2']:.2f} cm2",
        f"- GPU process proxy: {constants['computing_detail_constants']['logic_node']}",
        f"- GPU CI source: {constants['computing_detail_constants']['gpu_ci_source']}",
        f"- GPS for 5nm proxy: {constants['computing_detail_constants']['gps_5nm_g_per_cm2']:.1f} g/cm2",
        f"- MPS for 5nm proxy: {constants['computing_detail_constants']['mps_5nm_g_per_cm2']:.1f} g/cm2",
        f"- CPU count: {constants['computing_detail_constants']['cpu_count']}",
        f"- CPU model: {constants['computing_detail_constants']['cpu_model']}",
        f"- CPU effective die area: {constants['computing_detail_constants']['cpu_effective_die_area_cm2']:.2f} cm2",
        f"- CPU process proxy: {constants['computing_detail_constants']['cpu_logic_node']}",
        f"- CPU CI source: {constants['computing_detail_constants']['cpu_ci_region_mix']}",
        f"- GPS for 10nm proxy: {constants['computing_detail_constants']['gps_10nm_g_per_cm2']:.1f} g/cm2",
        f"- MPS for 10nm proxy: {constants['computing_detail_constants']['mps_10nm_g_per_cm2']:.1f} g/cm2",
        f"- HBM3 capacity: {constants['computing_detail_constants']['hbm3_capacity_gb']:.0f} GB",
        f"- HBM3 CI source: {constants['computing_detail_constants']['hbm3_ci_source']}",
        f"- HBM3 EPS/BD: {constants['computing_detail_constants']['hbm3_eps_over_bd_kwh_per_gb']:.3f} kWh/GB",
        f"- HBM3 non-electric carbon: {constants['computing_detail_constants']['hbm3_non_electric_kgco2e_per_gb']:.5f} kgCO2e/GB",
        f"- System DRAM capacity: {constants['computing_detail_constants']['system_dram_capacity_gb']:.0f} GB",
        f"- System DRAM technology proxy: {constants['computing_detail_constants']['system_dram_technology_proxy']}",
        f"- System DRAM embodied carbon: {constants['computing_detail_constants']['system_dram_embodied_carbon_g_per_gb']:.2f} g/GB",
        f"- System DRAM electric-carbon reference: {constants['computing_detail_constants']['system_dram_electric_carbon_ref_g_per_gb']:.2f} g/GB",
        f"- System DRAM reference CI: {constants['computing_detail_constants']['system_dram_ref_ci_gco2e_per_kwh']:.2f} gCO2e/kWh",
        f"- System DRAM EPS: {constants['computing_detail_constants']['system_dram_eps_kwh_per_gb']:.6f} kWh/GB",
        f"- System DRAM non-electric carbon: {constants['computing_detail_constants']['system_dram_non_electric_kgco2e_per_gb']:.5f} kgCO2e/GB",
        f"- SSD capacity: {constants['computing_detail_constants']['dgx_h100_ssd_capacity_gb']:.0f} GB",
        f"- SSD model: {constants['computing_detail_constants']['ssd_model']}",
        f"- SSD embodied carbon: {constants['computing_detail_constants']['ssd_embodied_carbon_g_per_gb']:.2f} g/GB",
        f"- SSD energy-carbon reference: {constants['computing_detail_constants']['ssd_energy_carbon_ref_g_per_gb']:.2f} g/GB",
        f"- SSD other-carbon reference: {constants['computing_detail_constants']['ssd_other_carbon_g_per_gb']:.2f} g/GB",
        f"- Auxiliary system overhead: {constants['computing_detail_constants']['auxiliary_system_overhead_fraction']:.2f}",
        "",
        "## Baseline Values",
        "",
        "Manufacturing and launch baseline values are taken from the LLMSpace Table 6 COTS experimental table in the provided figure. LLMSpace and NE re-entry are not reported there and are shown as `--`; DirtyBits re-entry is completed with the DirtyBits Falcon 9 re-entry calculation.",
        "",
        "| Carbon source | LLMSpace | NE | DirtyBits |",
        "|---|---:|---:|---:|",
    ]
    for row in rows:
        deterministic_md.append(
            f"| {row} | {fmt_value(baselines['LLMSpace'][row])} | "
            f"{fmt_value(baselines['NE'][row])} | {fmt_value(baselines['DirtyBits'][row])} |"
        )
    deterministic_md.append("")
    (OUT / "deterministic_values.md").write_text("\n".join(deterministic_md))

    print(f"Wrote {OUT / 'table3_values.csv'}")
    print(f"Wrote {OUT / 'table3_rows.tex'}")
    print(f"Wrote {OUT / 'table3_component_percentile_values.csv'}")
    print(f"Wrote {OUT / 'table3_component_percentile_rows.tex'}")
    print(f"Wrote {OUT / 'component_lifecycle_percentile_values.csv'}")
    print(f"Wrote {OUT / 'table3_legacy_values.csv'}")
    print(f"Wrote {OUT / 'table3_legacy_rows.tex'}")
    print(f"Wrote {OUT / 'deterministic_values.md'}")
    print(f"Wrote {OUT / 'deterministic_values.json'}")
    print(f"Wrote {OUT / 'computing_system_calculation.md'}")
    print(f"Wrote {OUT / 'launch_calculation.md'}")
    print(f"Wrote {OUT / 'launch_payload_utilization_data_used.csv'}")
    print(f"Wrote {OUT / 'launch_component_mass_breakdown.csv'}")


if __name__ == "__main__":
    main()
