"""Energy-range controls, result states, and CSV for batch composition screening."""

import streamlit as st

from energy_range import RANGE_REPORT_COLUMNS, parse_energy_bounds, select_energy_rows
from report_export import encode_report
from screening_view import ranking_chart, result_table
from vacrank import REPORT_COLUMNS


def energy_bounds(t):
    st.markdown(t("window"))
    columns = dict(zip(("lower", "upper"), st.columns(2)))
    values = {field: column.text_input(t(field), value=None, key=f"energy_{field}",
                                       placeholder=t("unbounded"))
              for field, column in columns.items()}
    bounds, errors = parse_energy_bounds(values["lower"] or "", values["upper"] or "")
    for field, error in errors.items():
        columns[field].error(t(error))
    return bounds


def clear_energy_bounds():
    st.session_state.energy_lower = ""
    st.session_state.energy_upper = ""


def show_formula_result(rows, controls, t):
    lower, upper, top_n = controls
    complete, hits = select_energy_rows(rows, lower, upper, top_n)
    st.html(f'<section class="vr-section"><h3>{t("results")}</h3></section>')
    with st.container(key="energy_summary"):
        st.caption(t("range_summary", total=len(complete), hits=len(hits), excluded=len(complete) - len(hits)))
    if not hits:
        numeric = [row["predicted_eV_per_O"] for row in complete if row["predicted_eV_per_O"] is not None]
        message = "range_empty"
        if numeric:
            if lower is not None and lower > max(numeric):
                message = "range_empty_lower"
            elif upper is not None and upper < min(numeric):
                message = "range_empty_upper"
            else:
                message = "range_empty_gap"
        with st.container(border=True, key="energy_empty"):
            st.markdown(f"**{t(message)}**")
            st.caption(t("range_empty_help"))
            st.button(t("clear_range"), on_click=clear_energy_bounds, key="clear_energy_range")
        return

    excluded = len(complete) != len(hits)
    audit = excluded and st.checkbox(t("full_batch"), key="range_audit")
    visible_rows = complete if audit else hits
    st.caption(f'{rows[0]["model_version"]} · {rows[0]["timestamp_utc"]}')
    if any(row["status"] == "Out-of-Scope" for row in visible_rows):
        st.caption(t("out_of_scope_hint"))
    st.download_button(
        t("download" if audit or not excluded else "download_filtered"),
        encode_report(visible_rows, (*REPORT_COLUMNS, *RANGE_REPORT_COLUMNS)),
        file_name=f'vacrank-{rows[0]["model_version"]}-results.csv',
        mime="text/csv", key="formula_result_download", on_click="ignore",
    )
    st.html(result_table(visible_rows, t))
    ranking_chart(visible_rows, t)
