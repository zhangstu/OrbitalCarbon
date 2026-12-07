# Table 3 Computing System Calculation

This note records the calculation process for the `Computing system` row in Table 3.

## Baseline Interpretation

- Configuration: Starlink-V1-class satellite with an NVIDIA DGX H100-class COTS node and Falcon-9 launch, following LLMSpace Table 6.
- Table 3 reports the manufacturing carbon of the computing hardware in the `Computing system` row; launch and re-entry allocation are reported in separate rows.
- LLMSpace uses the COTS DGX H100 `computing HW` manufacturing carbon reported in LLMSpace Table 6.
- NE and DirtyBits baseline columns use the LLMSpace Table 6 COTS experimental values shown in the provided figure.

## OrbitalCarbon Formula

GPU, CPU, HBM3, system DRAM, and storage are modeled separately, then a 10% auxiliary system overhead is applied:

```text
gpu_kg         = N_gpu * A_h100 / yield_5nm * (CI_TW * EPS_5nm / 1000 + (GPS_5nm + MPS_5nm) / 1000)
cpu_kg         = N_cpu * A_cpu / yield_10nm * (CI_US_IE * EPS_10nm / 1000 + (GPS_10nm + MPS_10nm) / 1000)
hbm3_kg        = C_hbm3 * (CI_KR * EPS_hbm3_per_GB / 1000 + alpha_hbm3)
system_dram_kg = C_dram * (CI_dram_table1 * EPS_ddr4_per_GB / 1000 + alpha_ddr4)
storage_kg     = C_ssd * (EPG_nytro3530 * CI_nand_table1 / median_CI_nand + alpha_nytro3530) / 1000
computing_kg   = (gpu_kg + cpu_kg + hbm3_kg + system_dram_kg + storage_kg) * (1 + overhead_fraction)
```

No residual calibration is applied in this recomputation; baseline values are used only for Table 3 comparison and delta columns.

## Inputs

- Monte Carlo samples: 50000
- Random seed: 20270707
- GPU count: 8
- H100 die area: 8.14 cm2
- CPU count: 2
- CPU effective die area: 16.00 cm2
- HBM3 capacity: 640 GB
- System DRAM capacity: 2048 GB
- SSD capacity: 30720 GB
- GPU manufacturing CI source: Taiwan 2024--2025 hourly lifecycle CI; median 526.345000 gCO2e/kWh
- HBM3 manufacturing CI source: South Korea 2024--2025 hourly lifecycle CI; median 423.080000 gCO2e/kWh
- CPU manufacturing CI source: United States/Ireland 50/50 2024--2025 hourly lifecycle CI; median 389.645000 gCO2e/kWh
- DRAM manufacturing CI source: Table 1 Memory(DRAM) region mixture; median 457.035000 gCO2e/kWh
- NAND manufacturing CI source: Table 1 Storage(NAND) region mixture; median 469.695000 gCO2e/kWh
- 5nm EPS weighted median: 2.595994 kWh/cm2
- 5nm yield weighted median: 0.910539
- 10nm EPS weighted median: 1.065023 kWh/cm2
- 10nm yield weighted median: 0.903451

## Deterministic Inputs

| Input | Value |
|---|---:|
| GPU count | 8 |
| H100 die area (cm2) | 8.140000 |
| 5nm GPS (g/cm2) | 225.000000 |
| 5nm MPS (g/cm2) | 500.000000 |
| CPU count | 2 |
| CPU effective die area (cm2) | 16.000000 |
| 10nm GPS (g/cm2) | 150.000000 |
| 10nm MPS (g/cm2) | 500.000000 |
| HBM3 capacity (GB) | 640.000000 |
| HBM3 EPS/BD (kWh/GB) | 0.075000 |
| HBM3 non-electric carbon (kgCO2e/GB) | 0.208720 |
| System DRAM capacity (GB) | 2048.000000 |
| DDR4 embodied carbon (g/GB) | 65.000000 |
| DDR4 electric carbon reference (g/GB) | 35.740000 |
| DDR4 reference CI (gCO2e/kWh) | 417.060000 |
| DDR4 EPS (kWh/GB) | 0.085695104 |
| DDR4 non-electric carbon (kgCO2e/GB) | 0.029260000 |
| SSD model embodied-carbon row | Seagate Nytro 3530 |
| SSD capacity (GB) | 30720.000000 |
| SSD embodied carbon (g/GB) | 6.270000 |
| SSD energy-carbon reference (g/GB) | 4.250000 |
| SSD other carbon (g/GB) | 2.020000 |
| Auxiliary system overhead fraction | 0.100000 |

## Baseline Computing-Hardware Values

Baseline computing-hardware values follow the LLMSpace Table 6 COTS experimental table in the provided figure.

| Baseline | Formula / source | kgCO2e | tCO2e |
|---|---|---:|---:|
| LLMSpace | Table 6 COTS DGX H100 `computing HW` | 960.000000 | 0.960000000 |
| NE | Table 6 COTS `computing HW` experimental value | 960.000000 | 0.960000000 |
| DirtyBits | Table 6 COTS `computing HW` experimental value | 960.000000 | 0.960000000 |

### LLMSpace CPA Reconstruction Check

LLMSpace Table 6 directly reports the COTS DGX H100 computing-hardware value used above. For auditing only, applying the LLMSpace component CPA constants directly to the same hardware capacities gives:

| Term | kgCO2e |
|---|---:|
| GPU | 195.360000 |
| CPU | 68.800000 |
| HBM | 1152.000000 |
| System DRAM | 819.200000 |
| Storage | 552.960000 |
| Total with 10% auxiliary overhead | 3067.152000 |

## Distribution Sources

The probability-distribution samples are not embedded in this note. The source files and deterministic mixture weights are:

- GPU CI: Taiwan hourly lifecycle CI files, data/snapshots_2026-02-10_TW-2024-hourly.csv, data/snapshots_2026-02-10_TW-2025-hourly.csv
- HBM3 CI: South Korea hourly lifecycle CI files, data/snapshots_2026-02-10_KR-2024-hourly.csv, data/snapshots_2026-02-10_KR-2025-hourly.csv
- CPU CI: United States hourly lifecycle CI files, data/snapshots_2026-02-10_US-2024-hourly.csv, data/snapshots_2026-02-10_US-2025-hourly.csv; Ireland hourly lifecycle CI files, data/snapshots_2026-02-10_IE-2024-hourly.csv, data/snapshots_2026-02-10_IE-2025-hourly.csv; mixture weights 50%/50%.
- DRAM CI: `data/memory_storage_manufacturing_ci_samples_2024_2025.csv`, `Memory(DRAM)` with Table 1 weights US 3%, China 18%, Taiwan 20%, Korea 52%, Japan 7%.
- SSD/NAND CI: `data/memory_storage_manufacturing_ci_samples_2024_2025.csv`, `Storage(NAND)` with Table 1 weights US 3%, China 26%, Taiwan 4%, Korea 30%, Japan 30%, Other 7%.
- EPS/yield: `data/eps_kde_figure2_style.csv` and `data/yield_kde_figure2_style.csv`; GPU uses 5nm distributions, CPU uses 10nm distributions.

## Median Breakdown

| Term | kgCO2e |
|---|---:|
| GPU | 149.572031 |
| CPU | 37.721329 |
| HBM3 | 153.888640 |
| System DRAM | 140.135755 |
| Memory total | 294.024395 |
| Storage | 192.614400 |
| Auxiliary overhead | 67.393216 |
| Computing total | 741.325371 |

## Monte Carlo Percentiles

| Term | 5th | 20th | Median | 80th | 95th |
|---|---:|---:|---:|---:|---:|
| gpu_kg | 108.497242 | 125.922851 | 147.719744 | 167.618316 | 183.949824 |
| cpu_kg | 26.989693 | 30.778424 | 36.839929 | 44.911032 | 53.962937 |
| hbm3_kg | 149.356960 | 151.685440 | 153.877600 | 155.774560 | 157.119520 |
| system_dram_kg | 119.995492 | 129.506381 | 140.157693 | 151.205643 | 161.011028 |
| memory_kg | 273.324470 | 283.050076 | 293.824982 | 304.991105 | 314.807484 |
| storage_kg | 155.729487 | 174.119825 | 192.562976 | 206.258440 | 218.044267 |
| auxiliary_overhead_kg | 61.233806 | 64.072854 | 66.980492 | 69.797508 | 72.352853 |
| total_kg | 673.571861 | 704.801394 | 736.785412 | 767.772588 | 795.881386 |

## Table Row Values

| Field | 5th | 20th | Median | 80th | 95th |
|---|---:|---:|---:|---:|---:|
| OrbitalCarbon computing system (tCO2e) | 0.673571861 | 0.704801394 | 0.736785412 | 0.767772588 | 0.795881386 |
| Rounded for Table 3 | 0.67 | 0.70 | 0.74 | 0.77 | 0.80 |
| LLMSpace delta (%) | 42.523768604 | 36.208584146 | 30.295739328 | 25.037024699 | 20.620989079 |
| LLMSpace rounded delta tuple (%) | 42.5 | 36.2 | 30.3 | 25.0 | 20.6 |
| NE delta (%) | 42.523768604 | 36.208584146 | 30.295739328 | 25.037024699 | 20.620989079 |
| NE rounded delta tuple (%) | 42.5 | 36.2 | 30.3 | 25.0 | 20.6 |
| DirtyBits delta (%) | 42.523768604 | 36.208584146 | 30.295739328 | 25.037024699 | 20.620989079 |
| DirtyBits rounded delta tuple (%) | 42.5 | 36.2 | 30.3 | 25.0 | 20.6 |

Therefore the Table 3 `Computing system` row is:

```text
Computing system
& 0.67 & 0.70 & 0.74 & 0.77 & 0.80 & 0.96 & (42.5/36.2/30.3/25.0/20.6)\% & 0.96 & (42.5/36.2/30.3/25.0/20.6)\% & 0.96 & (42.5/36.2/30.3/25.0/20.6)\% \\
```
