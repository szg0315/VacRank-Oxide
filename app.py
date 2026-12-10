"""VacRank-Oxide Streamlit workbench."""
from functools import partial
from html import escape
from pathlib import Path

import streamlit as st

from vacrank import ASSETS, DEMO_FORMULAS, formulas_from_csv, rank_formulas, rank_sites, site_columns, site_records
from formula_range_view import energy_bounds, show_formula_result
from screening_view import show_result
from formula_range_labels import text

st.set_page_config(page_title="VacRank-Oxide", layout="wide")

MODELS = {"v4": "v4 · Baldassarri / OQMD", "v5": "v5 · Baldassarri / OQMD", "v6": "v6 · Kumagai q=0"}
DEFAULT_FORMULAS = "CeO2\nCe0.95Sr0.05O2"
STYLES = """
<style>
.stMainBlockContainer {max-width: 75rem; padding-top: 4rem;}
[data-testid="stDecoration"] {display: none;}
[data-testid="stAppDeployButton"], [data-testid="stMainMenu"], #MainMenu {display: none;}
[data-testid="stSidebar"] {border-right: 1px solid #E5E7EB; background: #FFFFFF;}
[data-testid="stSidebar"] [role="radiogroup"] {gap: .55rem;}
.vr-masthead {display: flex; align-items: center; justify-content: space-between;
    flex-wrap: wrap; gap: .45rem 1rem; border-bottom: 1px solid #E5E7EB; padding-bottom: .6rem;}
.vr-masthead h1 {margin: 0; padding: 0; font-size: 1rem; line-height: 1.4; font-weight: 650;}
.vr-badge, .vr-tag {display: inline-block; padding: .15rem .4rem; border: 1px solid #E5E7EB;
    border-radius: .18rem; color: #1B365D; background: #F6F8FA; font-size: .78rem; line-height: 1.4;}
.vr-badge {white-space: nowrap;}
.vr-section {border-top: 1px solid #E5E7EB; padding-top: .85rem; margin-top: .45rem;}
.vr-section h3 {font-size: 1rem; padding: 0; margin: 0 0 .25rem;}
.st-key-energy_empty {background: #FFFFFF;}
.st-key-energy_lower input, .st-key-energy_upper input {font-family: monospace; text-align: right;}
.st-key-energy_summary [data-testid="stCaptionContainer"] p {white-space: nowrap; overflow-x: auto;}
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
.vr-priority {margin-left: .45rem; background: #1B365D; color: white; white-space: nowrap;}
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

ZH_UPLOAD_STYLES = """
<style>
[data-testid="stFileUploaderDropzone"] button {font-size: 0;}
[data-testid="stFileUploaderDropzone"] button > * {display: none;}
[data-testid="stFileUploaderDropzone"] button::after {content: "选择文件"; font-size: .875rem;}
[data-testid="stFileUploaderDropzoneInstructions"] > * {display: none;}
[data-testid="stFileUploaderDropzoneInstructions"]::after {content: "也可将文件拖到此处"; font-size: .875rem;}
</style>
"""

def masthead(badge, t):
    st.html(
        f'<header class="vr-masthead"><h1>{escape(t("title"))}</h1>'
        f'<span class="vr-badge">{escape(badge)}</span></header>'
    )


def sidebar(t):
    page = st.sidebar.radio(
        t("navigation"), ["formula", "site", "methods"], format_func=t, key="work_page",
    )
    with st.sidebar:
        st.markdown("---")
        st.subheader(t("controls"))
        if page == "formula":
            bounds = energy_bounds(t)
        else:
            st.markdown(t("window"))
            left, right = st.columns(2)
            lower = left.number_input(t("lower"), value=0.0, step=0.1, format="%.3f", key="window_lower")
            upper = right.number_input(t("upper"), value=5.0, step=0.1, format="%.3f", key="window_upper")
            if lower <= upper:
                st.session_state.valid_window = (lower, upper)
            else:
                st.warning(t("invalid_window"))
            bounds = st.session_state.get("valid_window", (0.0, 5.0))
        top_n = st.slider(t("top"), 1, 10, 3, key="window_top")
        st.caption(t("screening_hint"))
    return page, (*bounds, top_n) if bounds is not None else None


def formula_demo():
    st.session_state.formula_text = DEMO_FORMULAS
    st.session_state.formula_input = "paste_formula"


def formula_page(controls, t):
    version = st.session_state.get("formula_model", "v5")
    masthead(MODELS[version], t)
    st.header(t("formula"))
    st.caption(t("formula_caption"))
    settings, example = st.columns([3, 2], vertical_alignment="bottom")
    with settings:
        version = st.selectbox(t("dft"), ["v5", "v6"], index=None, format_func=MODELS.get, key="formula_model")
    with example:
        st.button(t("formula_demo"), on_click=formula_demo, key="formula_demo")
    source = st.radio(t("input"), ["paste_formula", "upload_csv"], index=None,
                      format_func=t, horizontal=True, key="formula_input")
    if source == "paste_formula":
        draft = st.text_area(t("formula_text"), value=None, key="formula_text",
                             height=100, help=t("formula_help"))
        formulas = [line.strip() for line in draft.splitlines() if line.strip()]
    else:
        upload = st.file_uploader(t("formula_file"), type=["csv"], key="formula_csv")
        try:
            formulas = formulas_from_csv(upload.getvalue().decode("utf-8-sig")) if upload else []
        except (ValueError, UnicodeError):
            st.error(t("bad_csv"))
            formulas = []
    if formulas and controls is not None:
        snapshot = (version, tuple(formulas))
        if snapshot != st.session_state.get("formula_snapshot"):
            st.session_state.formula_result = rank_formulas(formulas, version)
            st.session_state.formula_snapshot = snapshot
        show_formula_result(st.session_state.formula_result, controls, t)
    elif not formulas and source == "paste_formula":
        st.caption(t("formula_empty"))
    with st.expander(t("coverage_help")):
        st.markdown(t("coverage_copy"))


def site_demo():
    draft = (ASSETS / "example_site.json").read_text(encoding="utf-8")
    st.session_state.site_text = draft
    st.session_state.site_input = "paste_site"
    st.session_state.site_result = rank_sites(site_records(draft, "json"))


def site_page(controls, t):
    masthead(MODELS["v4"], t)
    st.header(t("site"))
    st.caption(t("site_caption"))
    st.button(t("site_demo"), on_click=site_demo, key="site_demo")
    columns = site_columns()
    st.download_button(
        t("template"), ",".join(["formula", "site_id", *columns]) + "\n",
        file_name="vacrank-v4-template.csv", mime="text/csv", on_click="ignore", key="site_template",
    )
    with st.expander(t("feature_help")):
        st.markdown(t("feature_copy"))
        st.code("\n".join(columns), language=None)
    source = st.radio(t("input"), ["paste_site", "upload_site"], index=None,
                      format_func=t, horizontal=True, key="site_input")
    if source == "paste_site":
        draft = st.text_area(t("site_text"), value=None, key="site_text", height=260)
        upload = None
    else:
        upload = st.file_uploader(t("site_file"), type=["json", "csv"], key="site_upload")
    if st.button(t("run_site"), type="primary", key="site_run"):
        st.session_state.pop("site_result", None)
        try:
            if source == "upload_site":
                if upload is None:
                    raise ValueError("Missing upload")
                draft, kind = upload.getvalue().decode("utf-8-sig"), Path(upload.name).suffix.lower()[1:]
            else:
                kind = "json"
            records = site_records(draft, kind)
            if not records:
                raise ValueError("Empty site records")
            with st.spinner(t("computing_site")):
                st.session_state.site_result = rank_sites(records)
        except (ValueError, OSError):
            st.error(t("bad_site"))
    show_result(st.session_state.get("site_result"), "site_result", controls, t)


def methods_page(language, t):
    masthead(t("methods_badge"), t)
    st.header(t("methods"))
    path = Path(__file__).with_name("METHODS.en.md" if language == "en" else "METHODS.md")
    st.markdown(path.read_text(encoding="utf-8"))


st.html(STYLES)
language = st.sidebar.radio("语言 / Language", ["zh", "en"], format_func={"zh": "中文", "en": "EN"}.get,
                            horizontal=True, key="work_language")
if language == "zh":
    st.html(ZH_UPLOAD_STYLES)
t = partial(text, language)

# Preserve text and input-mode choices when switching workbench pages.
for key, default in {
    "formula_text": DEFAULT_FORMULAS, "formula_input": "paste_formula", "formula_model": "v5",
    "site_text": "", "site_input": "paste_site",
    "energy_lower": "0.0", "energy_upper": "5.0",
}.items():
    st.session_state[key] = st.session_state.get(key, default)

page, controls = sidebar(t)
if page == "formula":
    formula_page(controls, t)
elif page == "site":
    site_page(controls, t)
else:
    methods_page(language, t)
