"""VacRank-Oxide Streamlit workbench."""
from functools import lru_cache
from html import escape
from pathlib import Path

import altair as alt
import streamlit as st

from vacrank import (ASSETS, DEMO_FORMULAS, coverage_index, formulas_from_csv,
                     rank_formulas, rank_sites, report_csv, site_columns, site_records)

st.set_page_config(page_title="VacRank-Oxide", layout="wide")

MODELS = {"v5": "v5 · Baldassarri / OQMD", "v6": "v6 · Kumagai q=0"}
BLUE = "#1B365D"
STYLES = """
<style>
.stMainBlockContainer {max-width: 75rem; padding-top: 4rem;}
[data-testid="stDecoration"] {display: none;}
[data-testid="stAppDeployButton"], [data-testid="stMainMenu"], #MainMenu {display: none;}
[data-testid="stSidebar"] {border-right: 1px solid #E5E7EB;}
[data-testid="stSidebar"] [role="radiogroup"] {gap: .55rem;}
.vr-masthead {display: flex; align-items: center; justify-content: space-between;
    flex-wrap: wrap; gap: .45rem 1rem; border-bottom: 1px solid #E5E7EB; padding-bottom: .6rem;}
.vr-masthead h1 {margin: 0; padding: 0; font-size: 1rem; line-height: 1.4; font-weight: 650;}
.vr-badge, .vr-tag {display: inline-block; padding: .15rem .4rem; border: 1px solid #E5E7EB;
    border-radius: .18rem; color: #1B365D; background: #F6F8FA; font-size: .78rem; line-height: 1.4;}
.vr-badge {white-space: nowrap;}
.vr-section {border-top: 1px solid #E5E7EB; padding-top: .85rem; margin-top: .45rem;}
.vr-section h3 {font-size: 1rem; padding: 0; margin: 0 0 .25rem;}
.vr-table-wrap {overflow: auto; max-height: 32rem; border: 1px solid #E5E7EB; scroll-margin-top: 4rem;}
.vr-table, .stMarkdown table {font-family: monospace; font-variant-numeric: tabular-nums;}
.vr-table {width: 100%; border-collapse: collapse; font-size: .85rem; color: #1F2937;}
.vr-table th, .vr-table td {padding: .6rem .75rem; border-bottom: 1px solid #E5E7EB; vertical-align: top; text-align: left;}
.vr-table th {position: sticky; top: 0; z-index: 1; background: #F6F8FA; font-weight: 650; white-space: nowrap;}
.vr-table tr:last-child td {border-bottom: 0;}
.vr-table th.vr-num, .vr-table td.vr-num {text-align: right; white-space: nowrap;}
.vr-table td:first-child, .vr-table code {white-space: nowrap; font-family: monospace;}
.vr-table details {min-width: 12rem;}
.vr-table summary {cursor: pointer; color: #1B365D; white-space: nowrap;}
.vr-table summary:focus-visible {outline: 2px solid #1B365D; outline-offset: 2px;}
.vr-table .vr-detail {font-family: sans-serif; font-size: .82rem; line-height: 1.5; margin-top: .55rem; min-width: 15rem;}
.vr-detail p {margin: .22rem 0;}
.vr-detail code {white-space: normal; overflow-wrap: anywhere;}
.vr-tag.is-exact {border-color: #B3C0D1; color: #1B365D;}
.vr-tag.is-muted {color: #4E5967; background: #FFFFFF;}
.vr-table .vr-empty {color: #607087;}
[data-testid="stTextArea"] textarea {font-family: monospace;}
.stMarkdown table {border: 1px solid #E5E7EB;}
.stMarkdown table th:nth-last-child(-n+2), .stMarkdown table td:nth-last-child(-n+2) {text-align: right;}
@media (max-width: 650px) {
    .vr-masthead {align-items: flex-start;}
    .vr-table td, .vr-table th {padding: .45rem .55rem;}
}
</style>
"""


def masthead(badge):
    st.html(
        '<header class="vr-masthead"><h1>VacRank-Oxide | Pre-DFT Oxygen Vacancy Formation Energy Workbench</h1>'
        f'<span class="vr-badge">{escape(badge)}</span></header>'
    )


@lru_cache(maxsize=2)
def matching_records(source):
    by_system, by_element = {}, {}
    for key in sorted(coverage_index(source)["compositions"]):
        elements = [part.split(":", 1)[0] for part in key.split("|")]
        by_system.setdefault("-".join(elements), []).append(key)
        for element in elements:
            by_element.setdefault(element, []).append(key)
    return by_system, by_element


def coverage_label(row):
    if row["status"] == "Out-of-Scope":
        return "[Out-of-Scope]", "is-muted"
    if row["composition_fingerprint_seen"] == "Yes":
        return "[● Exact Composition]", "is-exact"
    if row["chemical_system_seen"] == "Yes":
        return "[▲ Known System]", ""
    if row["elements_seen"] == "Yes":
        return "[■ Element-Only / Extrapolation]", ""
    if row["elements_seen"] == "No":
        return "[Unseen Elements / Extrapolation]", "is-muted"
    return "[Coverage Unknown]", "is-muted"


def coverage_detail(row):
    key = row["normalized_composition_fingerprint"]
    flags = (f'元素 {row["elements_seen"]} · 体系 {row["chemical_system_seen"]} · '
             f'精确组成 {row["composition_fingerprint_seen"]}')
    lines = [f"<p>{escape(flags)}</p>"]
    if key:
        elements = [part.split(":", 1)[0] for part in key.split("|")]
        source = "kumagai" if row["model_version"] == "v6" else "oqmd"
        systems, element_records = matching_records(source)
        system = "-".join(elements)
        lines.append(f"<p>查询指纹 <code>{escape(key)}</code></p>")
        if row["composition_fingerprint_seen"] == "Yes":
            lines.append(f"<p>训练集精确匹配 <code>{escape(key)}</code></p>")
        elif system in systems:
            matches = systems[system]
            examples = "<br>".join(f"<code>{escape(item)}</code>" for item in matches[:6])
            lines.append(f"<p>同体系训练组成 {len(matches)} 种<br>{examples}</p>")
            if len(matches) > 6:
                lines.append("<p>仅显示前 6 种。</p>")
        else:
            for elem in elements:
                matches = element_records.get(elem, [])
                description = (f"{len(matches)} 种，示例 <code>{escape(matches[0])}</code>"
                               if matches else "无记录")
                lines.append(f"<p>{escape(elem)} · {description}</p>")
    if row["detail"]:
        lines.append(f'<p>{escape(row["detail"])}</p>')
    return "".join(lines)


def result_table(rows):
    sites = rows[0]["model_version"] == "v4"
    head = '<th scope="col" class="vr-num">名次</th><th scope="col">化学式</th>'
    if sites:
        head += '<th scope="col">位点 ID</th>'
    head += ('<th scope="col" class="vr-num">Predicted E<sub>ov</sub> (eV/O)</th>'
             '<th scope="col">训练覆盖</th><th scope="col">状态</th>')
    body = []
    for row in rows:
        label, style = coverage_label(row)
        energy = row["predicted_eV_per_O"]
        value = f"{energy:.4f}" if energy is not None else '<span class="vr-empty">—</span>'
        site = f'<td><code>{escape(row["site_id"] or "—")}</code></td>' if sites else ""
        body.append(
            f'<tr><td class="vr-num">{row["rank"] or "—"}</td><td><code>{escape(row["formula"] or "—")}</code></td>'
            f'{site}<td class="vr-num">{value}</td><td><details>'
            f'<summary title="展开查看训练集匹配明细"><span class="vr-tag {style}">{escape(label)}</span></summary>'
            f'<div class="vr-detail">{coverage_detail(row)}</div></details></td>'
            f'<td title="{escape(row["detail"] or "", quote=True)}">{escape(row["status"])}</td></tr>'
        )
    return ('<div class="vr-table-wrap" role="region" aria-label="筛选结果，可滚动" tabindex="0">'
            '<table class="vr-table" aria-label="筛选结果"><thead><tr>' + head
            + '</tr></thead><tbody>' + "".join(body) + '</tbody></table></div>')


def ranking_chart(rows):
    valid = [r for r in rows if r["predicted_eV_per_O"] is not None]
    if len(valid) < 2:
        return
    first = valid[:24]
    sites = rows[0]["model_version"] == "v4"
    records = [{
        "rank": r["rank"],
        "candidate": f'{r["rank"]}. ' + (r["site_id"] or r["formula"] or f'Row {r["input_row"]}'),
        "energy": r["predicted_eV_per_O"],
    } for r in first]
    lo, hi = records[0]["energy"], records[-1]["energy"]
    pad = max(.03, (hi - lo) * .08)
    chart = (
        alt.Chart(alt.Data(values=records))
        .mark_circle(size=78, opacity=1)
        .encode(
            x=alt.X("energy:Q", title="Predicted E_ov (eV/O)",
                    scale=alt.Scale(domain=[lo - pad, hi + pad], nice=False, zero=False),
                    axis=alt.Axis(format=".3~f", tickCount=5)),
            y=alt.Y("candidate:N", sort=alt.SortField("rank", order="ascending"),
                    title="Vacancy site" if sites else "Candidate composition"),
            color=alt.condition(alt.datum.rank <= 3, alt.value(BLUE), alt.value("#8599B4")),
            tooltip=[alt.Tooltip("candidate:N", title="候选"),
                     alt.Tooltip("energy:Q", title="Predicted E_ov (eV/O)", format=".4f")],
        )
        .properties(height=max(110, len(first) * 23))
        .configure(background="#FFFFFF")
        .configure_view(stroke=None)
        .configure_axis(grid=False, domainColor="#AAB3BF", tickColor="#AAB3BF",
                        labelColor="#1F2937", titleColor="#1F2937", labelFont="monospace",
                        labelFontSize=12, titleFontSize=13, titlePadding=12, labelLimit=235)
    )
    st.html('<section class="vr-section"><h3>候选排序图</h3></section>')
    if len(first) < len(valid):
        st.caption(f"图中显示能量最低的 {len(first)} 条有效预测，完整批次见结果表与 CSV。")
    st.altair_chart(chart, width="stretch", theme=None)


def show_result(key):
    result = st.session_state.get(key)
    if result is None:
        return
    rows = result
    count = sum(r["predicted_eV_per_O"] is not None for r in rows)
    st.html('<section class="vr-section"><h3>筛选结果</h3></section>')
    st.caption(f"{rows[0]['model_version']} · {rows[0]['dft_reference']} · "
               f"{rows[0]['timestamp_utc']} · {count}/{len(rows)} 条有预测")
    if any(r["status"] == "Out-of-Scope" for r in rows):
        st.caption("Out-of-Scope 表示含训练中未见的元素，该行形成能留空。")
    st.html(result_table(rows))
    st.download_button(
        "下载完整 CSV",
        report_csv(rows),
        file_name=f"vacrank-{rows[0]['model_version']}-results.csv",
        mime="text/csv",
        key=key + "_download",
        on_click="ignore",
    )
    ranking_chart(rows)


def formula_demo():
    st.session_state.formula_text = DEMO_FORMULAS
    st.session_state.formula_input = "粘贴化学式"
    st.session_state.formula_result = rank_formulas(DEMO_FORMULAS.splitlines(), st.session_state.formula_model)


def formula_page():
    version = st.session_state.get("formula_model", "v5")
    masthead(MODELS[version])
    st.header("化学式批量初筛")
    st.caption("预测已记录氧位点的最低形成能，在同一 DFT 口径内排序。")
    settings, example = st.columns([3, 2], vertical_alignment="bottom")
    with settings:
        st.selectbox("DFT 参考口径", options=list(MODELS), format_func=MODELS.get, key="formula_model")
    with example:
        st.button("运行公开掺杂梯度示例", on_click=formula_demo)
    source = st.radio("输入方式", ["粘贴化学式", "上传 CSV"], horizontal=True, key="formula_input")
    if source == "粘贴化学式":
        text = st.text_area("化学式，每行一个", key="formula_text", height=140, placeholder="CeO2\nCe0.95Sr0.05O2")
        upload = None
    else:
        upload = st.file_uploader("上传 UTF-8 CSV，需含 formula 列", type=["csv"], key="formula_csv")
    if st.button("运行初筛", type="primary"):
        st.session_state.pop("formula_result", None)
        try:
            if source == "粘贴化学式":
                formulas = [line.strip() for line in text.splitlines() if line.strip()]
            else:
                if upload is None:
                    raise ValueError("请先选择 CSV 文件。")
                formulas = formulas_from_csv(upload.getvalue().decode("utf-8-sig"))
            if not formulas:
                raise ValueError("请至少输入一个化学式。")
            with st.spinner("正在计算候选形成能"):
                st.session_state.formula_result = rank_formulas(formulas, st.session_state.formula_model)
        except (ValueError, OSError) as exc:
            st.error(str(exc))
    show_result("formula_result")
    with st.expander("如何解读三层覆盖"):
        st.markdown(
            "**元素已见**检查每个元素是否在训练集里。"
            "**体系已见**检查完整元素集合，例如 Ce–O–Sr。"
            "**组成指纹匹配**检查归一化原子比例，同一化学式的整数倍视为相同。"
            "三层覆盖是训练范围信息，组成匹配仍可能对应不同晶型。"
        )


def site_demo():
    text = (ASSETS / "example_site.json").read_text(encoding="utf-8")
    st.session_state.site_text = text
    st.session_state.site_input = "粘贴特征 JSON"
    st.session_state.site_result = rank_sites(site_records(text, "json"))


def site_page():
    masthead("v4 · Baldassarri / OQMD")
    st.header("专家位点精筛")
    st.caption("每条记录对应一个氧位点，含 132 项 Magpie 组成统计和 1 项位点电负性差。")
    st.button("填充并预测公开留出位点", on_click=site_demo)
    st.download_button(
        "下载 133 列 CSV 模板",
        ",".join(["formula", "site_id", *site_columns()]) + "\n",
        file_name="vacrank-v4-template.csv",
        mime="text/csv",
        on_click="ignore",
    )
    with st.expander("特征格式"):
        st.markdown(
            "JSON 可为单个对象或对象数组。CSV 每行是一个位点，列名必须与模板完全一致。"
            "所有特征须为有限数值。可另填 **formula** 与 **site_id**。"
            "提供化学式时会核对其中 20 项组成统计，省略时三层覆盖显示 Unknown。"
            "位点特征键为 `electronegativity_1stNN`，沿用原表方向（选定近邻元素减氧的电负性）。"
            "目前由使用者提供符合原定义的位点特征。"
        )
        st.code("\n".join(site_columns()), language=None)
    source = st.radio("输入方式", ["粘贴特征 JSON", "上传 JSON / CSV"], horizontal=True, key="site_input")
    if source == "粘贴特征 JSON":
        text = st.text_area("位点特征 JSON", key="site_text", height=260)
        upload = None
    else:
        upload = st.file_uploader("上传 UTF-8 JSON 或 CSV", type=["json", "csv"], key="site_upload")
    if st.button("运行位点预测", type="primary"):
        st.session_state.pop("site_result", None)
        try:
            if source == "上传 JSON / CSV":
                if upload is None:
                    raise ValueError("请先选择 JSON 或 CSV 文件。")
                text, kind = upload.getvalue().decode("utf-8-sig"), Path(upload.name).suffix.lower()[1:]
            else:
                kind = "json"
            records = site_records(text, kind)
            if not records:
                raise ValueError("请至少提供一个位点记录。")
            with st.spinner("正在计算位点形成能"):
                st.session_state.site_result = rank_sites(records)
        except (ValueError, OSError) as exc:
            st.error(str(exc))
    show_result("site_result")


def methods_page():
    masthead("v4–v6 · 模型验证与数据出处")
    st.header("Benchmark & Data Attribution")
    st.markdown((Path(__file__).resolve().parent / "METHODS.md").read_text(encoding="utf-8"))


st.html(STYLES)
page = st.sidebar.radio(
    "工作页面", ["化学式批量初筛", "专家位点精筛", "Benchmark & Data Attribution"],
)
if page == "化学式批量初筛":
    formula_page()
elif page == "专家位点精筛":
    site_page()
else:
    methods_page()
