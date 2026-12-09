# OrbitalCarbon

This repository has the code and data for the paper:

> **Revealing the Overlooked Carbon Footprint of Computing Systems in Space via an Uncertainty-Aware Accounting Model**
> Xiaoyang Zhang, Fang He, Rui Liang, Kuai Dai.
> *Proceedings of the AAAI Conference on Artificial Intelligence (AAAI-27)*, 2027.

OrbitalCarbon is an uncertainty-aware carbon-accounting framework for the
manufacturing and launch emissions of orbital data centers. It models the
processors, memory, storage, satellite bus and communication subsystem,
batteries, solar arrays, and radiative cooling panels of an orbital data-center
node. Kernel density estimation (KDE) on collected data gives probability
distributions for the key uncertain parameters:

- launch payload utilization
- manufacturing-grid carbon intensity
- fab electricity per die area (EPS)
- fab yield
- rocket-stage production emissions

The paper's key data are summarized in [docs/appendix_data.md](docs/appendix_data.md).

## Repository layout

```
scripts/   Python scripts that build the distributions, run the evaluation, and draw the figures
data/      Derived datasets: KDE density grids, payload-utilization samples, evaluation results
docs/      Summary of the key data (appendix tables)
```

The plotting scripts write their figures to `Figures/`, which is created on first run.

## Requirements

- Python 3.9 or newer
- `numpy` and `matplotlib` (only the plotting scripts need them)

```bash
pip install numpy matplotlib
```

Run the scripts from the repository root, for example:

```bash
python scripts/compute_table7_empirical_kde.py
```

## Scripts

| Script | Purpose |
|---|---|
| `plot_payload_utilization_kde.py` | Falcon-9 LEO payload-utilization KDE (GCAT data) |
| `plot_launch_carbon_intensity_kde.py` | Falcon-9 launch carbon intensity per kg of delivered payload |
| `plot_launch_reentry_carbon_intensity_kde.py` | Launch and re-entry carbon-intensity KDE |
| `plot_rocket_manufacturing_cprod_kde.py` | Falcon-9 stage production-emission distributions |
| `plot_processor_manufacturing_ci_kde.py` | Capacity-weighted manufacturing CI for logic, DRAM, and NAND |
| `prepare_electricitymaps_dashboard_exports.py` | Standardizes Electricity Maps exports for the solar CI KDE |
| `plot_solar_manufacturing_ci_kde.py` | Production-weighted manufacturing CI for solar arrays |
| `plot_yield_eps_kde_figure2_style.py` | EPS and yield KDEs by process node |
| `compute_evaluation_table.py` | Deterministic evaluation constants and component values |
| `compute_table7_empirical_kde.py` | Empirical-input benchmark vs. OrbitalCarbon vs. baselines (evaluation table) |
| `plot_spacecarbon_manufacturing_launch_breakdown.py` | Manufacturing and launch carbon breakdown |
| `plot_spacecarbon_stage_total_ecdf.py` | Stage-total distributions |
| `plot_component_manufacturing_launch_share.py` | Manufacturing and launch shares per component |
| `plot_evaluation_*.py` | Additional evaluation figures |
| `download_electricitymaps_ci.py` | Downloads carbon-intensity data from the Electricity Maps API |

## Data sources and raw data

This repository contains the **derived** data used in the paper: KDE density
grids, summary statistics, and evaluation results. It does **not** contain the
raw hourly carbon-intensity data from Electricity Maps, or the per-sample
carbon-intensity files built from them. To regenerate those inputs:

1. Download the hourly life-cycle carbon intensity for 2024–2025 for Taiwan (TW),
   South Korea (KR), Japan (JP), China (CN), the United States (US), and Ireland (IE),
   and for 2025 for India (IN) and Vietnam (VN). Use the
   [Electricity Maps data portal](https://www.electricitymaps.com/data-portal)
   or `scripts/download_electricitymaps_ci.py` (this needs an API token in
   `ELECTRICITYMAPS_TOKEN`).
2. Save the exports as `data/snapshots_<date>_<ZONE>-<YEAR>-hourly.csv`.
3. Run `plot_processor_manufacturing_ci_kde.py`, `plot_solar_manufacturing_ci_kde.py`,
   and `plot_rocket_manufacturing_cprod_kde.py`. These rebuild the
   `*_samples_*.csv` files that the evaluation scripts read.

Other data sources:

- **Launch records:** GCAT Launch Vehicle Database by Jonathan C. McDowell
  (<https://planet4589.org/space/gcat/>), licensed CC BY 4.0.
- **Annual grid carbon intensity:** Ember and Our World in Data
  (`data/carbon-intensity-electricity-owid.csv`), licensed CC BY 4.0.
- **Wafer-fabrication capacity shares:** SIA & BCG, *Emerging Resilience in the
  Semiconductor Supply Chain* (2024).
- **Other parameters:** see the sources listed in [docs/appendix_data.md](docs/appendix_data.md).

## Citation

```bibtex
@inproceedings{zhang2027orbitalcarbon,
  title     = {Revealing the Overlooked Carbon Footprint of Computing Systems in Space via an Uncertainty-Aware Accounting Model},
  author    = {Zhang, Xiaoyang and He, Fang and Liang, Rui and Dai, Kuai},
  booktitle = {Proceedings of the AAAI Conference on Artificial Intelligence},
  year      = {2027}
}
```

## License

The code is released under the [MIT License](LICENSE). The third-party data
keep their original licenses.
