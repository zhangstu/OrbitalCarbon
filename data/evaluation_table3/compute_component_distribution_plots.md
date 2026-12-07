# Compute Component Carbon Distribution Plots

This file records the calculation used by `scripts/plot_evaluation_compute_component_distributions.py`.

## Scope

- Plotted components: GPU, CPU, Memory, Storage.
- Unit: tCO2e manufacturing carbon.
- OrbitalCarbon distributions are Monte Carlo outputs with the same sample count and seed used by Table 3.
- Baseline papers do not provide GPU/CPU/memory/storage separable values in the Table 3 comparison frame.
- Therefore LLMSpace, NE, and DirtyBits component markers are proportional allocations of each recomputed deterministic computing total using OrbitalCarbon component median shares.
- Baseline computing totals (LLMSpace/NE/DirtyBits): 0.960000000/0.970993000/6.211011520 tCO2e.

## Main Assumptions

- GPU: 8 NVIDIA H100 GPUs, 8.14 cm2 die area each, 5nm proxy, Taiwan 2024--2025 hourly lifecycle CI.
- CPU: 2 Intel Xeon 8480C CPUs, 16.00 cm2 effective logic area each, 10nm proxy, United States/Ireland 50/50 2024--2025 hourly lifecycle CI.
- Memory: 640 GB HBM3 with South Korea 2024--2025 hourly lifecycle CI plus 2048 GB system DRAM with Table 1 Memory(DRAM) region-mixture CI.
- Storage: 30720 GB enterprise NVMe SSD, using the Seagate Nytro 3530 row (6.27/4.25/2.02 g/GB embodied/energy/other).

## Median Shares Used For Baseline Allocation

| Component | OrbitalCarbon median | Median share | LLMSpace allocated | NE allocated | DirtyBits allocated |
|---|---:|---:|---:|---:|---:|
| GPU | 0.147729088 | 0.220078469 | 0.211275330 | 0.213694653 | 1.366909904 |
| CPU | 0.036746067 | 0.054742220 | 0.052552531 | 0.053154313 | 0.340004560 |
| Memory | 0.293837485 | 0.437742525 | 0.420232824 | 0.425044927 | 2.718823864 |
| Storage | 0.192943792 | 0.287436787 | 0.275939315 | 0.279099108 | 1.785273192 |

## OrbitalCarbon Percentiles And Baselines

| Component | P5 | P10 | P50 | P90 | P95 | LLMSpace | NE | DirtyBits |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| GPU | 0.108362468 | 0.115555030 | 0.147729088 | 0.176859538 | 0.183835194 | 0.211275330 | 0.213694653 | 1.366909904 |
| CPU | 0.027023953 | 0.028501322 | 0.036746067 | 0.049825961 | 0.053873410 | 0.052552531 | 0.053154313 | 0.340004560 |
| Memory | 0.273633889 | 0.277996214 | 0.293837485 | 0.310722396 | 0.314889123 | 0.420232824 | 0.425044927 | 2.718823864 |
| Storage | 0.155921146 | 0.164563298 | 0.192943792 | 0.211153450 | 0.218244404 | 0.275939315 | 0.279099108 | 1.785273192 |

## Output Figures

- `Figures/evaluation_compute_component_distributions.pdf`
- `Figures/evaluation_compute_component_distributions.png`
- `Figures/evaluation_gpu_carbon_distribution.pdf`
- `Figures/evaluation_cpu_carbon_distribution.pdf`
- `Figures/evaluation_memory_carbon_distribution.pdf`
- `Figures/evaluation_storage_carbon_distribution.pdf`
