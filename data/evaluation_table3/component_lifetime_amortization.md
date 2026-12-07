# Component Lifetime Carbon Amortization

This file records the calculation used by `scripts/plot_evaluation_component_lifetime_amortization.py`.

## Definition

For component `i` and assumed service lifetime `L`, annualized embodied carbon is `A_i(L) = C_i^lifecycle / L`.

- `C_i^lifecycle` is the joint Monte Carlo sum of manufacturing, launch, and re-entry carbon for that component.
- The same realization is summed before percentiles are calculated, so dependence through payload utilization is preserved.
- The figure reports the median as a line and P5--P95 as a shaded band.
- Lifetimes span 1--5 years. Annualization allocates one lifecycle footprint over the assumed lifetime; it does not model replacement cycles.
- Units are tCO2e per year.

## Lifecycle Carbon Before Annualization

| Component | P5 | P20 | Median | P80 | P95 |
|---|---:|---:|---:|---:|---:|
| Radiative cooling | 31.695 | 31.834 | 32.529 | 32.933 | 78.060 |
| Satellite bus and communication | 31.035 | 31.174 | 31.869 | 32.273 | 77.400 |
| Computing system | 23.780 | 23.952 | 24.487 | 24.825 | 60.139 |
| Solar array | 10.286 | 10.482 | 10.697 | 10.935 | 21.660 |
| Battery | 6.853 | 6.882 | 7.029 | 7.115 | 16.664 |

The complete 1--5 year values are in `data/evaluation_table3/component_lifetime_annualized_carbon.csv`.

## Output Figures

- `Figures/evaluation_component_lifetime_amortization.pdf` (wide)
- `Figures/evaluation_component_lifetime_amortization_column.pdf` (AAAI column layout)
- PNG and SVG versions of both layouts are generated alongside the PDFs.
