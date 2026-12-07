# Key Data Used in OrbitalCarbon

This document reproduces the appendix tables of the paper. The evaluated
configuration is a Starlink-V1-class satellite with a DGX H100-class node, a Si
solar array, an NMC battery, and an aluminum honeycomb radiative cooling panel,
launched by Falcon 9. For uncertain parameters, the tables give the number of
empirical samples *N* and the 5th (P5), 50th (P50), and 95th (P95) empirical
percentiles of the samples that the KDEs are fitted to. "Derived" means the value
is computed from the inputs listed with it.

## Launch parameters of Falcon 9

| Parameter | Value | Source |
|---|---|---|
| Stage production emissions, stage 1 / stage 2 | 423.0 / 108.5 tCO2 | Ohs et al., *Dirty Bits in Low-Earth Orbit*, 2025 |
| Electricity share of production emissions | 29% | Derived from Kukreja, Oughton & Linares, 2025 |
| Manufacturing electricity, stage 1 / stage 2 | 300.7 / 77.1 MWh | Derived (rocket production decomposition) |
| Non-electricity production carbon, stage 1 / stage 2 | 300.3 / 77.0 tCO2 | Derived (rocket production decomposition) |
| LEO payload capacity (expendable) | 22,800 kg | Wikipedia, *Falcon 9*; Jiang et al., *LLMSpace*, 2026 |
| Launch carbon intensity at full utilization | 14.5 kgCO2/kg | Jiang et al., *LLMSpace*, 2026 |
| Payload utilization P5 / P50 / P95 | 0.175 / 0.706 / 0.768 | GCAT (McDowell) |
| Payload utilization samples | 341 LEO launches, 2024–2026 | GCAT (McDowell) |

## Manufacturing-electricity carbon intensity (gCO2/kWh)

These values are computed from hourly life-cycle carbon intensity data from Electricity
Maps. Mixtures are weighted by 2022 wafer-fabrication capacity (SIA & BCG,
2024) or by 2024 PV module production (pv magazine / IEA-PVPS).

| Hardware | Region(s) | N | P5 | P50 | P95 |
|---|---|---:|---:|---:|---:|
| GPU | Taiwan | 17,544 | 426.5 | 526.3 | 595.2 |
| CPU | US, Ireland | 35,088 | 158.8 | 389.6 | 504.3 |
| HBM3 | Korea | 17,544 | 328.9 | 423.1 | 489.7 |
| DRAM | capacity-weighted mixture | 20,000 | 343.2 | 457.0 | 576.3 |
| NAND | capacity-weighted mixture | 20,000 | 337.1 | 469.7 | 562.1 |
| Solar array | production-weighted mixture | 8,760 | 376.4 | 498.3 | 589.8 |
| Rocket | US | 17,544 | 333.1 | 409.7 | 477.1 |

Wafer-fabrication capacity shares in 2022 (SIA & BCG, *Emerging Resilience in
the Semiconductor Supply Chain*, 2024):

| Technology | US | China | Taiwan | Korea | Japan | Europe | Other |
|---|---:|---:|---:|---:|---:|---:|---:|
| <10 nm logic | 0% | 0% | 69% | 31% | 0% | 0% | 0% |
| 10–22 nm logic | 28% | 6% | 40% | 4% | 0% | 13% | 8% |
| 28 nm+ logic | 8% | 33% | 30% | 5% | 10% | 4% | 9% |
| DRAM | 3% | 18% | 20% | 52% | 7% | 0% | 0% |
| NAND | 3% | 26% | 4% | 30% | 30% | 0% | 7% |

Solar module production in 2024 (pv magazine, citing IEA-PVPS): China 629 GW
(86.4%), India 24 GW (3.3%), United States 23 GW (3.2%), Vietnam 20 GW (2.7%),
Other 32 GW (4.4%); total 728 GW.

## Semiconductor fabrication parameters

EPS is the fab electricity per die area, in kWh/cm². The EPS samples combine STEC, ACT, and imec
estimates, adjusted by TSMC efficiency data. Yield *Y* is computed from TSMC
defect densities with the Poisson model for a 1 cm² die.

| Node | EPS P50 (P5–P95) | N | Y P50 (P5–P95) | N |
|---|---|---:|---|---:|
| 5 nm | 2.70 (1.81–3.18) | 8 | 0.911 (0.895–0.920) | 21 |
| 7 nm | 1.62 (1.10–2.75) | 10 | 0.899 (0.874–0.904) | 21 |
| 10 nm | 1.00 (0.60–1.87) | 10 | 0.908 (0.865–0.910) | 21 |
| 14/16 nm | 0.47 (0.28–1.55) | 10 | 0.910 (0.831–0.931) | 33 |
| 28 nm | 0.59 (0.34–1.26) | 10 | – | – |

## Computing hardware of the DGX H100-class node

| Parameter | Value | Source |
|---|---|---|
| GPU | 8× H100, TSMC 4N | NVIDIA DGX H100 user guide; NVIDIA Hopper architecture |
| GPU die area | 8.14 cm² | NVIDIA Hopper architecture |
| CPU | 2× Xeon 8480C, Intel 7 | NVIDIA DGX H100 user guide; Wikipedia, *Sapphire Rapids* |
| CPU die area | 16.0 cm² (4 tiles × 4.0 cm²) | Wikipedia, *Sapphire Rapids* |
| Gas emissions per die area, 5 / 10 nm | 225 / 150 gCO2/cm² | ACT (Gupta et al., 2022) |
| Material emissions per die area | 500 gCO2/cm² | ACT (Gupta et al., 2022); Boyd, 2011 |
| HBM3 capacity | 640 GB | NVIDIA DGX H100 user guide |
| HBM3 electricity per GB; non-electric carbon | 0.075 kWh/GB; 208.72 gCO2/GB | |
| System DRAM capacity | 2,048 GB | NVIDIA DGX H100 user guide |
| DRAM total embodied carbon (DDR4) | 65 gCO2/GB | ACT (Gupta et al., 2022) |
| DRAM electricity per GB; non-electric carbon | 0.0857 kWh/GB; 29.26 gCO2/GB | |
| SSD capacity | 30,720 GB (8 × 3.84 TB) | NVIDIA DGX H100 user guide |
| SSD electricity per GB; non-electric carbon | 0.0090 kWh/GB; 2.02 gCO2/GB | |
| Auxiliary components | +10% | Jiang et al., *LLMSpace*, 2026; NVIDIA HGX H100 PCF |

## Peripheral technologies

| Subsystem | Parameter | Value | Source |
|---|---|---|---|
| Si solar array | areal mass density | 1 kg/m² | Jiang et al., *LLMSpace*, 2026 |
| | conversion efficiency | 0.17 | Jiang et al., *LLMSpace*, 2026 |
| | manufacturing carbon intensity | 80 kgCO2/m² | Jiang et al., *LLMSpace*, 2026 |
| | electricity share of manufacturing carbon | 40.7% | European Commission JRC, EUR 40302, 2025 |
| NMC battery | specific mass | 4.5 kg/kWh | Jiang et al., *LLMSpace*, 2026 |
| | manufacturing carbon intensity | 80 kgCO2/kWh | Jiang et al., *LLMSpace*, 2026 |
| Aluminum honeycomb radiator | areal mass density | 2.8 kg/m² | Jiang et al., *LLMSpace*, 2026 |
| | emissivity | 0.95 | Jiang et al., *LLMSpace*, 2026 |
| | manufacturing carbon intensity | 13.8 kgCO2/kg | Jiang et al., *LLMSpace*, 2026 |

## Component-level reference values (tCO2)

Values are taken from the COTS configuration of LLMSpace (Jiang et al., 2026).
Launch values are given at full payload utilization and are divided by the
sampled utilization. Mass is derived as launch carbon / 14.5 kgCO2/kg (kg).
Solar-array manufacturing carbon is rescaled by the sampled manufacturing CI.
Computing hardware is modeled bottom-up (see the computing hardware table above).

| Component | Manufacturing | Launch (full utilization) | Mass (kg) |
|---|---:|---:|---:|
| Solar array | 3.25 | 0.59 | 40.7 |
| Computing hardware | bottom-up | 1.89 | 130.3 |
| Cooling panel | 2.29 | 2.41 | 166.2 |
| Battery | 0.63 | 0.51 | 35.2 |
| Satellite bus + communication | 1.63 | 2.41 | 166.2 |
