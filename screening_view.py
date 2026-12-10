"""Render screening results and the matching reproducible CSV."""

from functools import lru_cache
from html import escape

import altair as alt
import streamlit as st

from report_export import encode_report
from screening import SCREENING_COLUMNS, screen_results
from vacrank import REPORT_COLUMNS, coverage_index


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
        return "out_of_scope", "is-muted"
    if row["composition_fingerprint_seen"] == "Yes":
        return "exact", "is-exact"
    if row["chemical_system_seen"] == "Yes":
        return "system", ""
    if row["elements_seen"] == "Yes":
        return "element_only", ""
    if row["elements_seen"] == "No":
        return "unseen", "is-muted"
    return "unknown", "is-muted"


def detail_text(row, t):
    if row["unseen_elements"]:
        return t("missing_elements", elements=row["unseen_elements"])
    if row["status"] == "Invalid input":
        return t("invalid_row")
    if row["status"] == "Invalid prediction":
        return t("invalid_value")
    if row["model_version"] == "v4" and row["detail"] and not row["formula"]:
        return t("site_no_formula")
    return ""


def coverage_detail(row, t):
    key = row["normalized_composition_fingerprint"]
    flags = " · ".join(f"{t(label)} {t(row[field])}" for label, field in (
        ("flag_element", "elements_seen"), ("flag_system", "chemical_system_seen"),
        ("flag_exact", "composition_fingerprint_seen"),
    ))
    lines = [f"<p>{escape(flags)}</p>"]
    if key:
        elements = [part.split(":", 1)[0] for part in key.split("|")]
        systems, element_records = matching_records("kumagai" if row["model_version"] == "v6" else "oqmd")
        system = "-".join(elements)
        lines.append(f'<p>{t("fingerprint")} <code>{escape(key)}</code></p>')
        if row["composition_fingerprint_seen"] == "Yes":
            lines.append(f'<p>{t("exact_record")} <code>{escape(key)}</code></p>')
        elif system in systems:
            matches = systems[system]
            examples = "<br>".join(f"<code>{escape(item)}</code>" for item in matches[:6])
            lines.append(f'<p>{t("system_records", count=len(matches))}<br>{examples}</p>')
            if len(matches) > 6:
                lines.append(f'<p>{t("first_six")}</p>')
        else:
            for element in elements:
                matches = element_records.get(element, [])
                description = (f'{t("element_records", count=len(matches))} <code>{escape(matches[0])}</code>'
                               if matches else t("no_records"))
                lines.append(f"<p>{escape(element)} · {description}</p>")
    detail = detail_text(row, t)
    if detail:
        lines.append(f"<p>{escape(detail)}</p>")
    return "".join(lines)


def result_table(rows, t):
    sites = rows[0]["model_version"] == "v4"
    head = f'<th scope="col" class="vr-num">{t("rank")}</th><th scope="col">{t("composition")}</th>'
    if sites:
        head += f'<th scope="col">{t("site_id")}</th>'
    head += (f'<th scope="col" class="vr-num">{t("energy")} E<sub>ov</sub> (eV/O)</th>'
             f'<th scope="col">{t("match")}</th><th scope="col">{t("coverage")}</th><th scope="col">{t("status")}</th>')
    body = []
    for row in rows:
        label, style = coverage_label(row)
        energy = row["predicted_eV_per_O"]
        value = f"{energy:.4f}" if energy is not None else '<span class="vr-empty">—</span>'
        site = f'<td><code>{escape(row["site_id"] or "—")}</code></td>' if sites else ""
        match = t({"Yes": "in", "No": "out", "Unknown": "no_energy"}[row["target_window_match"]])
        priority = (f' <span class="vr-tag vr-priority">{t("priority", position=row["target_priority"])}</span>'
                    if row["target_priority"] else "")
        status = t("out_of_scope" if row["status"] == "Out-of-Scope" else row["status"])
        body.append(
            f'<tr><td class="vr-num">{row["rank"] or "—"}</td><td><code>{escape(row["formula"] or "—")}</code></td>'
            f'{site}<td class="vr-num">{value}</td><td>{match}{priority}</td><td><details>'
            f'<summary title="{t("expand_coverage")}"><span class="vr-tag {style}">{t(label)}</span></summary>'
            f'<div class="vr-detail">{coverage_detail(row, t)}</div></details></td>'
            f'<td title="{escape(detail_text(row, t), quote=True)}">{status}</td></tr>'
        )
    return (f'<div class="vr-table-wrap" role="region" aria-label="{t("results")}" tabindex="0">'
            f'<table class="vr-table" aria-label="{t("results")}"><thead><tr>{head}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


def ranking_chart(rows, t):
    valid = [row for row in rows if row["predicted_eV_per_O"] is not None]
    if not valid:
        return
    highlighted = [row for row in valid if row["target_priority"]]
    ordinary = [row for row in valid if not row["target_priority"]]
    displayed = highlighted + ordinary[:24 - len(highlighted)]
    records = [{
        "rank": row["rank"],
        "candidate": f'{row["rank"]}. ' + (row["site_id"] or row["formula"] or t("row", number=row["input_row"])),
        "energy": row["predicted_eV_per_O"],
        "in_window": row["target_window_match"] == "Yes",
        "highlighted": row["target_priority"] is not None,
        "match": t("in" if row["target_window_match"] == "Yes" else "out"),
    } for row in displayed]
    lo, hi = min(row["energy"] for row in records), max(row["energy"] for row in records)
    pad = max(.03, (hi - lo) * .08)
    energy_label = f'{t("energy")} E_ov (eV/O)'
    candidate_label = t("vacancy_site" if rows[0]["model_version"] == "v4" else "candidate")
    chart = (
        alt.Chart(alt.Data(values=records)).mark_circle(opacity=1)
        .encode(
            x=alt.X("energy:Q", title=energy_label,
                    scale=alt.Scale(domain=[lo - pad, hi + pad], nice=False, zero=False),
                    axis=alt.Axis(format=".3~f", tickCount=5)),
            y=alt.Y("candidate:N", sort=alt.SortField("rank", order="ascending"), title=candidate_label),
            color=alt.condition(alt.datum.in_window, alt.value("#1B365D"), alt.value("#C4CBD3")),
            size=alt.condition(alt.datum.highlighted, alt.value(130), alt.value(62)),
            tooltip=[alt.Tooltip("candidate:N", title=candidate_label),
                     alt.Tooltip("energy:Q", title=energy_label, format=".4f"),
                     alt.Tooltip("match:N", title=t("match"))],
        )
        .properties(height=max(110, len(records) * 23))
        .configure(background="#FFFFFF")
        .configure_view(stroke=None)
        .configure_axis(grid=False, domainColor="#AAB3BF", tickColor="#AAB3BF",
                        labelColor="#1F2937", titleColor="#1F2937", labelFont="monospace",
                        labelFontSize=12, titleFontSize=13, titlePadding=12, labelLimit=190)
    )
    st.html(f'<section class="vr-section"><h3>{t("chart")}</h3></section>')
    if len(records) < len(valid):
        st.caption(t("chart_limit", shown=len(records), total=len(valid)))
    st.altair_chart(chart, width="stretch", theme=None)


def show_result(rows, key, controls, t):
    if not rows:
        return
    rows = screen_results(rows, *controls)
    count = sum(row["predicted_eV_per_O"] is not None for row in rows)
    hits = sum(row["target_window_match"] == "Yes" for row in rows)
    st.html(f'<section class="vr-section"><h3>{t("results")}</h3></section>')
    st.caption(f'{rows[0]["model_version"]} · {rows[0]["timestamp_utc"]} · '
               + t("count", valid=count, total=len(rows), matches=hits))
    if any(row["status"] == "Out-of-Scope" for row in rows):
        st.caption(t("out_of_scope_hint"))
    st.html(result_table(rows, t))
    st.download_button(
        t("download"), encode_report(rows, (*REPORT_COLUMNS, *SCREENING_COLUMNS)),
        file_name=f'vacrank-{rows[0]["model_version"]}-results.csv',
        mime="text/csv", key=key + "_download", on_click="ignore",
    )
    ranking_chart(rows, t)
