# Evaluation Table 3 Deterministic Values

All values below are deterministic constants used by `scripts/compute_evaluation_table.py`. Probability-distribution sample vectors are not embedded here; their source files and summary statistics are recorded in `computing_system_calculation.md` and `deterministic_values.json`.

## System Configuration

- Satellite platform: Starlink-V1-class
- Compute node: NVIDIA DGX H100 COTS node
- Radiation-hardened hardware: excluded
- Baseline frame: LLMSpace Table 6 COTS configuration

## Launch and Re-entry

- Falcon 9 payload capacity: 22800 kg
- Full-utilization launch intensity: 14.50 kgCO2e/kg
- Falcon 9 second-stage + fairing re-entry mass: 5700 kg
- Re-entry factor: 119.2 kgCO2e/kg
- Full-utilization re-entry intensity with payload burn-up: 149.00 kgCO2e/kg payload
- DirtyBits Falcon 9 re-entry intensity used for DirtyBits: 158.03 kgCO2e/kg payload
- Baseline launch values are taken directly from the LLMSpace Table 6 COTS experiment rather than recomputed with DirtyBits factors.
- LLMSpace and NE baseline re-entry values are not reported in LLMSpace Table 6 COTS and are shown as dashes.
- DirtyBits baseline re-entry values are completed with the DirtyBits Falcon 9 re-entry intensity.
- Payload mass inferred from LLMSpace COTS launch allocation: 538.62 kg
- Baseline component entries in the expanded table use only the manufacturing and launch values reported in LLMSpace Table 6 COTS.
- Payload utilization source: data/falcon9_payload_utilization_leo_percent.csv
- Payload utilization data used: data/evaluation_table3/launch_payload_utilization_data_used.csv
- Launch component mass breakdown: data/evaluation_table3/launch_component_mass_breakdown.csv
- Payload utilization filter: Launch_Date year >= 2024
- Payload utilization sample count after year filter: 341
- Payload utilization uncertainty: empirical resampling with replacement, used only to sample OrbitalCarbon launch/re-entry uncertainty.
- Payload utilization distribution for used records (5th/20th/median/80th/95th): 0.1754/0.6798/0.7061/0.7566/0.7675

## Baseline Computing Values

- LLMSpace computing hardware: 960.00 kgCO2e (0.960000 tCO2e), from LLMSpace Table 6 COTS DGX H100 computing-HW.
- NE computing hardware: 960.00 kgCO2e (0.960000 tCO2e), from LLMSpace Table 6 COTS `computing HW`.
- DirtyBits computing hardware: 960.00 kgCO2e (0.960000 tCO2e), from LLMSpace Table 6 COTS `computing HW`.
- These baseline values are used only for Table 3 comparison and delta columns; they are not used as OrbitalCarbon residual calibration.

## OrbitalCarbon Manufacturing Constants

- Solar-array aggregate manufacturing baseline: 3250 kgCO2e
- Solar-array electricity-share parameter: 0.407
- Solar-array reference manufacturing CI: 492.320162 gCO2e/kWh (mean of production-weighted 2025 solar manufacturing CI samples)
- Solar-array manufacturing formula: baseline * ((1 - electricity_share) + electricity_share * sampled_CI / reference_CI)
- Battery manufacturing: 630 kgCO2e
- Radiative-cooling manufacturing: 2290 kgCO2e
- Satellite bus and communication manufacturing: 1630 kgCO2e

## Computing Detail Constants

- GPU count: 8
- H100 die area: 8.14 cm2
- GPU process proxy: 5nm proxy for 4nm COTS H100
- GPU CI source: Taiwan 2024--2025 hourly lifecycle CI
- GPS for 5nm proxy: 225.0 g/cm2
- MPS for 5nm proxy: 500.0 g/cm2
- CPU count: 2
- CPU model: Intel Xeon Platinum 8480C
- CPU effective die area: 16.00 cm2
- CPU process proxy: 10nm proxy for Intel 7 Sapphire Rapids
- CPU CI source: United States 50%, Ireland 50%, 2024--2025 hourly lifecycle CI
- GPS for 10nm proxy: 150.0 g/cm2
- MPS for 10nm proxy: 500.0 g/cm2
- HBM3 capacity: 640 GB
- HBM3 CI source: South Korea 2024--2025 hourly lifecycle CI
- HBM3 EPS/BD: 0.075 kWh/GB
- HBM3 non-electric carbon: 0.20872 kgCO2e/GB
- System DRAM capacity: 2048 GB
- System DRAM technology proxy: 10nm DDR4
- System DRAM embodied carbon: 65.00 g/GB
- System DRAM electric-carbon reference: 35.74 g/GB
- System DRAM reference CI: 417.06 gCO2e/kWh
- System DRAM EPS: 0.085695 kWh/GB
- System DRAM non-electric carbon: 0.02926 kgCO2e/GB
- SSD capacity: 30720 GB
- SSD model: Seagate Nytro 3530
- SSD embodied carbon: 6.27 g/GB
- SSD energy-carbon reference: 4.25 g/GB
- SSD other-carbon reference: 2.02 g/GB
- Auxiliary system overhead: 0.10

## Baseline Values

Manufacturing and launch baseline values are taken from the LLMSpace Table 6 COTS experimental table in the provided figure. LLMSpace and NE re-entry are not reported there and are shown as `--`; DirtyBits re-entry is completed with the DirtyBits Falcon 9 re-entry calculation.

| Carbon source | LLMSpace | NE | DirtyBits |
|---|---:|---:|---:|
| Total lifecycle embodied carbon | 16.57 | 12.90 | 11.87 |
| Launch | 7.81 | 6.71 | 5.40 |
| Re-entry | -- | -- | -- |
| Computing system | 0.96 | 0.96 | 0.96 |
| Satellite bus and communication | 1.63 | 2.94 | 1.63 |
| Solar array | 3.25 | -- | 3.25 |
| Battery | 0.63 | -- | 0.63 |
| Radiative cooling | 2.29 | 2.29 | -- |
