### Grouped Validation Results

| Model | Prediction Target | Groups and Samples | MAE (eV/O) | RMSE (eV/O) |
|---|---|---|---:|---:|
| v4 site ensemble | Individual oxygen site | Five OQMD development folds grouped by parent, 925 parents / 2,136 sites | 0.378, parent-weighted | 0.572, site-level |
| v4 site ensemble | Individual oxygen site | Previously examined holdout, 232 parents / 541 sites | 0.321, parent-weighted | 0.521, site-level |
| v5 OQMD composition | Lowest recorded site energy per parent | Five folds of 925 development parents | 0.701 | — |
| v5 OQMD composition | Lowest recorded site energy per parent | 232 previously examined holdout parents | 0.696 | 0.955 |
| v6 Kumagai composition | Lowest recorded site energy per reduced composition | 824 compositions in 679 chemical systems, pooled out-of-fold scores from five grouped folds | 0.625 | 0.831 |

For v4, the parent-weighted MAE averages the absolute errors within each parent and then weights parents equally. Grouping by parent keeps its sites out of the opposite split. Each v6 fold holds out whole element sets and tests new combinations of known elements. The OQMD holdout was used repeatedly for exploratory checks. The v6 scores are out-of-fold estimates from the same source, and the shipped v6 model was refit on that full dataset. Interpret each row in the context of its target and validation protocol.

### References and Scope

- **v4 / v5 Baldassarri / OQMD** use neutral-vacancy DFT reference values from the public table. The source study uses PBE(+U) and an OQMD-corrected oxygen reference of −4.523 eV/O.
- **v6 Kumagai q=0** uses the minimum recorded neutral site energy per reduced composition under the original settings and energy reference. Cross-source differences also reflect material distributions, structures, and site coverage.
- Composition mode supports prioritizing follow-up under a single DFT reference. Polymorphism, distinct oxygen sites, dopant segregation, and oxygen nonstoichiometry require more information. The lowest **recorded** energy depends on which sites were calculated. Use additional evidence when assessing catalytic activity or stability.
- v4 requires 133 numeric features for one oxygen site in a parent structure. Identical local descriptors within the same parent can give the same result. Feature reconstruction directly from a CIF still needs validation.
- The three coverage levels check elements, their complete set, and exact normalized atomic fractions. The 925 OQMD training-parent compositions were reconstructed through unique matches to 20 Magpie statistics. Kumagai coverage comes from formulas in the training table. Independent external applicability and candidate-level prediction intervals remain to be validated.

### Data and Software Attribution

1. **Baldassarri, B.; He, J.; Gopakumar, A.; Griesemer, S.; Salgado-Casanova, A. J. A.; Liu, T.-C.; Torrisi, S. B.; Wolverton, C.** (2023). *A dataset of DFT-computed oxygen vacancy formation energies of metal oxides*, version 1, Zenodo. [Data DOI 10.5281/zenodo.10028980](https://doi.org/10.5281/zenodo.10028980) · [Paper DOI 10.1021/acs.chemmater.3c02251](https://doi.org/10.1021/acs.chemmater.3c02251). The source data are licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The workbench uses models trained on these data, a reconstructed training-composition index, and features from one public holdout example.
2. **Kumagai, Y.; Tsunoda, N.; Takahashi, A.; Oba, F.** (2021). *Insights into oxygen vacancies from high-throughput first-principles calculations*. Physical Review Materials 5, 123803. [Paper DOI 10.1103/PhysRevMaterials.5.123803](https://doi.org/10.1103/PhysRevMaterials.5.123803) · [Public data repository](https://github.com/kumagai-group/oxygen_vacancies_db). The repository declares [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) for the data. The workbench uses `charge0.csv` from the recorded source revision to train v6 and generate its coverage index.
3. Composition statistics use the Magpie elemental property tables distributed with [matminer](https://github.com/hackingmaterials/matminer). The source revision and checksums are in `assets/magpie/source.json`. The upstream license is included in `MATMINER-LICENSE.txt`. Cite Ward et al., *A general-purpose machine learning framework for predicting properties of inorganic materials*, npj Computational Materials 2, 16028 (2016). [DOI 10.1038/npjcompumats.2016.28](https://doi.org/10.1038/npjcompumats.2016.28)

**Licenses.** VacRank-Oxide's own software code is MIT-licensed. The licenses and attributions above apply separately to the two source datasets and their corresponding materials. See `assets/manifest.json` for model versions, the Kumagai source revision, and bundled asset checksums.
