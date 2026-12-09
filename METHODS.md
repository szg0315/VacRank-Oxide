### 分组验证结果

| 模型 | 预测对象 | 分组与样本 | MAE (eV/O) | RMSE (eV/O) |
|---|---|---|---:|---:|
| v4 位点集成 | 单个氧位点 | OQMD 开发集五折按母体分组，925 母体 / 2,136 位点 | 0.378 母体等权 | 0.572 位点 |
| v4 位点集成 | 单个氧位点 | 旧留出复核，232 母体 / 541 位点 | 0.321 母体等权 | 0.521 位点 |
| v5 OQMD 化学式 | 每个母体已记录位点的最低值 | 925 开发母体五折 | 0.701 | — |
| v5 OQMD 化学式 | 每个母体已记录位点的最低值 | 232 个旧留出母体 | 0.696 | 0.955 |
| v6 Kumagai 化学式 | 每个约化组成已记录位点的最低值 | 824 组成，679 个化学体系整组五折折外汇总 | 0.625 | 0.831 |

v4 先在各母体内平均绝对误差，再在母体间等权平均。按母体切分可防止同一母体的位点跨训练与验证。v6 每折将同一元素集合的所有组成一起留出，测的是已知元素的新组合。OQMD 留出结果曾多轮用于探索性复核。v6 分数来自同源折外验证，交付模型在该库全量重训。以上属于不同目标或验证安排，各自行内解读。

### 参考与适用边界

- **v4 / v5 Baldassarri / OQMD** 使用公开表的中性空位 DFT 参考。源研究使用 PBE(+U) 与 OQMD 校正氧参考（−4.523 eV/O）。
- **v6 Kumagai q=0** 使用 Kumagai 中性位点表并按约化组成取最小值，沿用其计算设置和能量参考。跨口径差值同时受材料分布、结构、位点覆盖及 DFT 条件影响。
- 化学式模式适合按同一口径规划进一步复核。同组成异晶型、不同氧位点、掺杂偏析和氧非化学计量需要额外信息。最低**记录**值受原数据计算过的位点约束。模型差值和形成能排序不能直接解释为催化活性或稳定性。
- v4 的输入是给定母体结构中某个氧位点的 133 项数值特征。同一母体同一种近邻描述可能给出相同结果。完整 CIF 到原特征的重建尚待验证。
- 三层覆盖依次核查元素、完整元素集合和精确归一化原子分数。OQMD 的 925 个训练母体组成由源表 20 项 Magpie 统计量唯一匹配重建。Kumagai 覆盖直接来自训练表的公式。训练覆盖属于描述性证据，独立外部适用性及候选级预测区间仍待验证。

### 数据与软件署名

1. **Baldassarri, B.; He, J.; Gopakumar, A.; Griesemer, S.; Salgado-Casanova, A. J. A.; Liu, T.-C.; Torrisi, S. B.; Wolverton, C.** (2023). *A dataset of DFT-computed oxygen vacancy formation energies of metal oxides*, version 1, Zenodo. [数据 DOI 10.5281/zenodo.10028980](https://doi.org/10.5281/zenodo.10028980) · [论文 DOI 10.1021/acs.chemmater.3c02251](https://doi.org/10.1021/acs.chemmater.3c02251). 源数据按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 提供。平台使用该数据训练的模型、重建的训练组成索引及一条公开留出示例的输入特征。
2. **Kumagai, Y.; Tsunoda, N.; Takahashi, A.; Oba, F.** (2021). *Insights into oxygen vacancies from high-throughput first-principles calculations*. Physical Review Materials 5, 123803. [论文 DOI 10.1103/PhysRevMaterials.5.123803](https://doi.org/10.1103/PhysRevMaterials.5.123803) · [公开数据仓库](https://github.com/kumagai-group/oxygen_vacancies_db). 源数据按仓库声明使用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。平台使用固定来源提交的 `charge0.csv` 训练 v6 并生成覆盖索引。
3. 组成统计使用 [matminer](https://github.com/hackingmaterials/matminer) 中的 Magpie 元素属性表。固定来源、提交和哈希见 `assets/magpie/source.json`。上游许可原文随项目保存在 `MATMINER-LICENSE.txt`。引用 Ward 等，*A general-purpose machine learning framework for predicting properties of inorganic materials*，npj Computational Materials 2, 16028 (2016)。[DOI 10.1038/npjcompumats.2016.28](https://doi.org/10.1038/npjcompumats.2016.28)

**许可区分。** VacRank-Oxide 自有软件代码使用 MIT。两套原始数据及其数据归属资料按上列许可署名，独立于 MIT 代码许可。模型版本、Kumagai 数据提交和交付资产校验值见 `assets/manifest.json`。
