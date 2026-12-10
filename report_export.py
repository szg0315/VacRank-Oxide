"""Encode stable CSV reports with optional screening columns."""

import csv
import io


def encode_report(rows, columns):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, columns)
    writer.writeheader()
    for row in rows:
        safe = row.copy()
        # Neutralize spreadsheet formulas in user-controlled report text.
        for column in ("formula", "site_id", "detail"):
            value = safe.get(column)
            if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
                safe[column] = "'" + value
        writer.writerow(safe)
    return output.getvalue().encode("utf-8-sig")
