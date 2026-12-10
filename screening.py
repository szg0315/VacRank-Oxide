"""Decorate predictions with screening metadata without changing model outputs."""

SCREENING_COLUMNS = (
    "target_window_match", "target_min_eV_per_O", "target_max_eV_per_O",
    "top_n_highlight", "target_priority",
)


def screen_results(rows, lower, upper, top_n):
    screened = []
    hits = 0
    for row in rows:
        energy = row["predicted_eV_per_O"]
        in_window = energy is not None and lower <= energy <= upper
        if in_window:
            hits += 1
        screened.append(dict(
            row,
            target_window_match="Yes" if in_window else "Unknown" if energy is None else "No",
            target_min_eV_per_O=lower,
            target_max_eV_per_O=upper,
            top_n_highlight=top_n,
            target_priority=hits if in_window and hits <= top_n else None,
        ))
    return screened
