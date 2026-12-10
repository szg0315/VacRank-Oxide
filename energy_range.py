"""Interpret optional energy bounds and prepare screening rows."""

import math

from screening import SCREENING_COLUMNS, screen_results

RANGE_REPORT_COLUMNS = (*SCREENING_COLUMNS, "e_ov_min", "e_ov_max")


def parse_energy_bounds(lower_text, upper_text):
    bounds, errors = [], {}
    for field, text in (("lower", lower_text), ("upper", upper_text)):
        if not text.strip():
            bounds.append(None)
            continue
        try:
            value = float(text)
        except ValueError:
            value = math.nan
        if not math.isfinite(value):
            errors[field] = "bound_finite"
        elif value < 0:
            errors[field] = "bound_nonnegative"
        bounds.append(value)
    lower, upper = bounds
    if not errors and lower is not None and upper is not None and lower > upper:
        errors["upper"] = "bound_order"
    return (None if errors else (lower, upper)), errors


def select_energy_rows(rows, lower, upper, top_n):
    complete = screen_results(
        rows, -math.inf if lower is None else lower, math.inf if upper is None else upper, top_n,
    )
    for row in complete:
        row.update(target_min_eV_per_O=lower, target_max_eV_per_O=upper,
                   e_ov_min="None" if lower is None else lower,
                   e_ov_max="None" if upper is None else upper)
    if lower is None and upper is None:
        return complete, complete
    return complete, [row for row in complete if row["target_window_match"] == "Yes"]
