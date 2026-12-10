# VacRank-Oxide

面向 DFT 前筛选的开源氧空位形成能工作台。输入一批化学式或专家提供的位点特征，按同一 DFT 口径排序并导出报告。

## Live Interactive Workbenches

Try **VacRank-Oxide** directly in your browser without local installation:

- **International Mirror (Streamlit Community Cloud):** [Launch Workbench](https://vacrank-oxide.streamlit.app/)
- **Mainland China Mirror (ModelScope Studio — No Proxy Required):** [Launch Workbench](https://www.modelscope.cn/studios/szg0315/VacRank-Oxide)

> **Note:** Free-tier cloud instances automatically sleep after extended periods of inactivity. If a workbench is waking up, please allow 30–60 seconds for initialization, or run locally via `streamlit run app.py`.

## 魔搭创空间（ModelScope Studio）

1. 打开[魔搭创空间](https://modelscope.cn/studios)，创建创空间。若页面提供 GitHub 导入，选择 `szg0315/VacRank-Oxide` 仓库的 `main` 分支。也可在「空间文件」上传项目文件，或使用创空间提供的 Git 仓库同步项目。
2. 在部署设置中选择 **Streamlit** 框架和 **CPU** 资源。根目录的 `configuration.json` 记录框架和入口。若页面要求填写入口，填 `app.py`。若镜像可选 Python 版本，优先选 **Python 3.11**。依赖由根目录的 `requirements.txt` 提供。
3. 构建完成后，打开应用运行「公开掺杂梯度示例」，确认结果表和排序图正常显示。需要分享给其他用户时，将创空间设为公开。

手动同步时，保留仓库目录结构，包括 `assets/`、`.streamlit/` 和项目根目录的 Python 模块。相关操作见[魔搭创空间入门](https://modelscope.cn/posts/434564)。

## 预测能量范围筛选

在「化学式批量初筛」的左侧控制台设置 `E_ov` 上下限。默认范围为 **0–5 eV/O**。端点计入命中，单侧或双侧留空表示相应方向不限。输入后按 Enter 或移出输入框即可应用，切换 v5 / v6 时保留输入。范围无效时，页面会在输入框旁提示，并暂时隐藏结果。

结果区显示候选总数、命中和筛除数量。启用范围时，默认展示并导出命中项，可勾选「查看并导出完整批次」核对被筛除的记录。零命中时可从空状态卡片一键清除上下限。双侧不限时保留完整批次，包括缺少预测值的记录。

空状态会根据候选能量区分下限过高、上限过严和区间无交集。

初筛 CSV 保留原有列，并在末尾附加 `e_ov_min` 与 `e_ov_max`。导出命中项和导出完整批次均记录实际应用的区间，便于复核各行的命中标记。只有留空的边界写为 `None`。

## 本地运行

支持 Python 3.10、3.11 和 3.13。进入此项目目录后创建独立环境并安装依赖。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

macOS / Linux 用 `.venv/bin/python` 运行后两条命令。模型、属性表和覆盖索引随项目提供，应用启动和推理只读本目录，初次依赖安装需要访问软件源。网页默认在终端显示的本地地址打开。

| 工作页面 | 输入 | 输出 |
|---|---|---|
| 化学式批量初筛 | 每行一个化学式，或 UTF-8 CSV 的 `formula` 列 | 预测最低记录形成能、排序、三层训练覆盖、逐行状态。Kumagai 未见元素标记 Out-of-Scope，其他行继续 |
| 专家位点精筛 | 133 个有限数值的 JSON 对象或对象数组，或对应列名的 CSV。可另填 `formula` 和 `site_id` | 位点形成能。提供化学式时核对组成统计并标记训练覆盖，否则三个覆盖字段为 Unknown |
| Benchmark & Data Attribution | 无需输入 | 分组验证结果、模型边界、引用及许可 |

两种输入页都有可直接运行的公开例子。结果 CSV 含 UTC 时间、口径、模型版本、原输入行和三个覆盖标记。位点报告另含推理所用 133 项特征的 JSON 文本。两种化学式模型各自排序。见 [方法学与数据署名](METHODS.md)。

## Streamlit Community Cloud

推送到 GitHub 后，从 Community Cloud 选择该仓库、`main` 分支和入口文件 `app.py`。在 Advanced settings 中选择 Python 3.11。平台从仓库根目录读取 `requirements.txt` 和 `.streamlit/config.toml`。

## 开发与核对

```text
python -m unittest discover -s tests -v
```

`vacrank.py` 实现输入与批次排序，`app.py` 提供三个工作页面。原始 `.joblib` 权重与从中导出的 `.npz` 树参数一同发布，SHA-256 记录在 `assets/manifest.json`。应用使用已打包的 `.npz` 推理，沿用树的分裂阈值、叶节点预测值和集成权重。

维护者可在原始训练环境使用 scikit-learn 1.9.1 和 joblib 1.6.0，运行 `python tools/export_models.py` 从现有 `.joblib` 重新导出树参数。需要连同属性表、覆盖索引和示例重建时，运行 `python tools/prepare_assets.py <研究项目目录>`，并提供经校验的公开源表和原训练产物。

## 双端发布

在项目的 `.venv` 安装 `requirements.txt` 和 `requirements-dev.txt`。浏览器检查使用本机 Chrome 或 Edge。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
pwsh -NoProfile -File tools/release.ps1 -CheckOnly
# 通过自测后提交，再从干净的 main 分支发布。
pwsh -NoProfile -File tools/release.ps1
```

脚本会运行单元测试，检查桌面与窄屏页面、排序图及 CSV 下载，然后预检两端的推送。默认将本地 `main` 发布到 `origin/main` 和 `modelscope/master`。`-DryRun` 运行完整预检。若创空间更改了默认分支，可用 `-ModelScopeBranch` 指定新的分支。推送后在两个平台分别查看构建状态。

首次为魔搭配置凭据时，在[魔搭访问令牌页](https://www.modelscope.cn/my/myaccesstoken)创建有写权限的令牌，再在本机终端执行下列命令，并在隐藏的提示中粘贴令牌。凭据交给本机 Git Credential Manager，远程 URL 中无需填写令牌。

```powershell
pwsh -NoProfile -File tools/release.ps1 -ConfigureModelScopeCredential
```

## 许可

VacRank-Oxide 自有软件代码和配套文档采用 [MIT](LICENSE)。`assets/` 保留第三方来源和数据派生关系，MIT 代码许可不代替源数据及引用要求。两套训练数据的作者、DOI 和 CC BY 4.0 许可见 [方法学与数据署名](METHODS.md)。
