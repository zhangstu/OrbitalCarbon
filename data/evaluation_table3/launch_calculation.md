# Table 3 Launch Calculation

This note records the data and calculation used for the `Launch` row in Table 3.

## Inputs

- Source data: data/falcon9_payload_utilization_leo_percent.csv
- Data used after year filter: data/evaluation_table3/launch_payload_utilization_data_used.csv
- Filter: Launch_Date year >= 2024
- Used launch records: 341
- Monte Carlo samples: 50000
- Random seed: 20270707
- Payload mass inferred from LLMSpace launch allocation: 538.620689655 kg
- Falcon 9 full-utilization launch intensity: 14.500000000 kgCO2e/kg payload
- Baseline launch values: LLMSpace Table 6 COTS experimental values from the provided figure

## Formula

```text
payload_mass_kg = LLMSpace_launch_tCO2e * 1000 / Falcon9_full_utilization_launch_intensity
OrbitalCarbon_launch_tCO2e = payload_mass_kg * Falcon9_full_utilization_launch_intensity / sampled_payload_utilization / 1000
Baseline_launch_tCO2e = reported LLMSpace Table 6 COTS launch value for each baseline column
Delta_percent = (baseline_tCO2e - OrbitalCarbon_percentile_tCO2e) / OrbitalCarbon_percentile_tCO2e * 100
```

## Payload Utilization Data Summary

| Statistic | Value |
|---|---:|
| 5th | 0.175438596 |
| 20th | 0.679824561 |
| median | 0.706140351 |
| 80th | 0.756578947 |
| 95th | 0.767543860 |

## Component Mass Breakdown

| Component | LLMSpace COTS launch (tCO2e) | Inferred mass (kg) |
|---|---:|---:|
| Solar array | 0.59 | 40.689655172 |
| Battery | 0.51 | 35.172413793 |
| Radiative cooling | 2.41 | 166.206896552 |
| Computing system | 1.89 | 130.344827586 |
| Satellite bus and communication | 2.41 | 166.206896552 |
| Total | 7.81 | 538.620689655 |

## Recomputed Table 3 Launch Row

| Column | Value |
|---|---:|
| OrbitalCarbon 5th (tCO2e) | 10.175314286 |
| OrbitalCarbon 20th (tCO2e) | 10.322782609 |
| OrbitalCarbon Median (tCO2e) | 11.060124224 |
| OrbitalCarbon 80th (tCO2e) | 11.488258065 |
| OrbitalCarbon 95th (tCO2e) | 59.356000000 |
| LLMSpace value (tCO2e) | 7.810000000 |
| LLMSpace delta tuple | (-23.2/-24.3/-29.4/-32.0/-86.8)\% |
| NE value (tCO2e) | 6.710000000 |
| NE delta tuple | (-34.1/-35.0/-39.3/-41.6/-88.7)\% |
| DirtyBits value (tCO2e) | 5.400000000 |
| DirtyBits delta tuple | (-46.9/-47.7/-51.2/-53.0/-90.9)\% |

## LaTeX Row

```tex
Launch
& 10.18 & 10.32 & 11.06 & 11.49 & 59.36 & 7.81 & (-23.2/-24.3/-29.4/-32.0/-86.8)\% & 6.71 & (-34.1/-35.0/-39.3/-41.6/-88.7)\% & 5.40 & (-46.9/-47.7/-51.2/-53.0/-90.9)\% \\
```
