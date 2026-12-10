"""Local inference and portable input/report formats."""
import csv
import io
import json
import math
import re
from datetime import datetime, timezone
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

import numpy as np
from pymatgen.core import Composition, Element

from tree_inference import predict

ASSETS = Path(__file__).resolve().parent / "assets"
PROPERTIES = ("Number", "AtomicWeight", "Electronegativity", "CovalentRadius")
STATS = ("minimum", "maximum", "range", "mean", "avg_dev")
COLUMNS = [f"MagpieData {stat} {prop}" for prop in PROPERTIES for stat in STATS]
REFERENCES = {
    "v4": "Baldassarri / OQMD · neutral vacancy",
    "v5": "Baldassarri / OQMD · neutral vacancy",
    "v6": "Kumagai · q=0",
}
COVERAGE_COLUMNS = ("elements_seen", "chemical_system_seen", "composition_fingerprint_seen")
REPORT_COLUMNS = (
    "rank", "input_row", "site_id", "formula", "normalized_composition_fingerprint",
    "predicted_eV_per_O", "model_version", "dft_reference", *COVERAGE_COLUMNS,
    "unseen_elements", "status", "detail", "timestamp_utc", "site_features_json",
)
DEMO_FORMULAS = """CeO2
ZrO2
TiO2
ZnO
Ce0.95Sr0.05O2
Ce0.90Sr0.10O2
Ce0.85Sr0.15O2
Ce0.95Fe0.05O2
Ce0.95Co0.05O2"""
SUBSCRIPTS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")


def composition(formula):
    clean = formula.translate(SUBSCRIPTS).strip()
    tokens = re.findall(r"[A-Z][a-z]?|\d+(?:\.\d+)?|\.\d+|[()]", clean, flags=re.ASCII)
    if not tokens or "".join(tokens) != clean:
        raise ValueError("请输入带元素符号的氧化物化学式，例如 Ce0.95Sr0.05O2。")
    stack = [{}]
    i = 0
    while i < len(tokens):
        token = tokens[i]
        i += 1
        if token == "(":
            stack.append({})
            continue
        if token == ")":
            if len(stack) == 1 or not stack[-1]:
                raise ValueError("化学式中的括号未正确配对或为空。")
            unit = stack.pop()
        elif token[0].isalpha():
            unit = {Element(token).symbol: Fraction(1)}
        else:
            raise ValueError("数字须紧随元素或右括号。")
        scale = Fraction(1)
        if i < len(tokens) and tokens[i][0] in "0123456789.":
            scale = Fraction(tokens[i])
            i += 1
        for element, amount in unit.items():
            stack[-1][element] = stack[-1].get(element, 0) + amount * scale
    if len(stack) != 1:
        raise ValueError("化学式中的括号未正确配对。")
    amounts = stack[0]
    if "O" not in amounts or len(amounts) < 2 or any(v <= 0 for v in amounts.values()):
        raise ValueError("化学式需含氧和至少一种其他元素，且原子数须为正。")
    return amounts


def fingerprint(amounts):
    fractions = {e: v if isinstance(v, Fraction) else Fraction(str(v)) for e, v in amounts.items()}
    total = sum(fractions.values())
    return "|".join(f"{e}:{fractions[e] / total}" for e in sorted(fractions))


@lru_cache(maxsize=1)
def element_tables():
    columns = []
    for prop in PROPERTIES:
        lines = (ASSETS / "magpie" / f"{prop}.table").read_text(encoding="utf-8").splitlines()
        columns.append([float(s) if s.strip().lower() not in ("", "missing") else np.nan for s in lines])
    return np.array(columns).T


def composition_stats(values, weights):
    low, high = np.min(values, axis=0), np.max(values, axis=0)
    mean = weights @ values
    return np.column_stack((low, high, high - low, mean, weights @ abs(values - mean)))


def describe(formula):
    # Preserve v5/v6 floating-point feature generation at tree thresholds.
    amounts = Composition(formula.translate(SUBSCRIPTS).strip(), strict=True).get_el_amt_dict()
    values = element_tables()[[Element(e).Z - 1 for e in amounts]]
    if not np.isfinite(values).all():
        raise ValueError("Magpie 元素属性表缺少此组成所需的数值。")
    weights = np.array(list(amounts.values()))
    result = []
    for column in values.T:
        mean = np.average(column, weights=weights)
        result.extend([min(column), max(column), np.ptp(column), mean,
                       np.average(abs(column - mean), weights=weights)])
    return result


@lru_cache(maxsize=2)
def coverage_index(source):
    data = json.loads((ASSETS / f"{source}_coverage.json").read_bytes())
    return {field: frozenset(data[field]) for field in ("elements", "systems", "compositions")}


@lru_cache(maxsize=3)
def artifact(version):
    with np.load(ASSETS / f"{version}.npz", allow_pickle=False) as model:
        return dict(model)


def site_columns():
    return artifact("v4")["features"].tolist()


def base_row(version, timestamp, position, formula="", site_id=""):
    return dict.fromkeys(REPORT_COLUMNS) | dict(
        input_row=position, formula=formula, site_id=site_id, model_version=version,
        dft_reference=REFERENCES[version], timestamp_utc=timestamp,
        elements_seen="Unknown", chemical_system_seen="Unknown", composition_fingerprint_seen="Unknown",
    )


def add_coverage(row, amounts, index):
    key = fingerprint(amounts)
    missing = sorted(set(amounts) - index["elements"])
    row.update(
        normalized_composition_fingerprint=key,
        elements_seen="No" if missing else "Yes",
        chemical_system_seen="Yes" if "-".join(sorted(amounts)) in index["systems"] else "No",
        composition_fingerprint_seen="Yes" if key in index["compositions"] else "No",
        unseen_elements=", ".join(missing),
    )
    return missing


def finish(rows, model, batch):
    if batch:
        values = predict(model, np.array([x for _, x in batch], dtype=float))
        for (row, _), pred in zip(batch, values):
            if math.isfinite(pred):
                row["predicted_eV_per_O"] = float(pred)
            else:
                row.update(status="Invalid prediction", detail="模型返回非有限数值。")
    valid = sorted((r for r in rows if r["predicted_eV_per_O"] is not None),
                   key=lambda r: (r["predicted_eV_per_O"], r["input_row"]))
    for rank, row in enumerate(valid, 1):
        row["rank"] = rank
    return valid + [r for r in rows if r["predicted_eV_per_O"] is None]


def rank_formulas(formulas, version):
    if version not in ("v5", "v6"):
        raise ValueError("化学式模式只接受 v5 或 v6。")
    index = coverage_index("oqmd" if version == "v5" else "kumagai")
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rows, batch = [], []
    for position, formula in enumerate(formulas, 1):
        row = base_row(version, ts, position, formula=formula)
        rows.append(row)
        try:
            amounts = composition(formula)
            missing = add_coverage(row, amounts, index)
            if missing and version == "v6":
                row.update(status="Out-of-Scope", detail="Kumagai 训练集未覆盖：" + ", ".join(missing))
                continue
            x = describe(formula)
        except (ValueError, TypeError, IndexError, KeyError) as exc:
            row.update(status="Invalid input", detail=str(exc))
            continue
        row["status"] = "Predicted" if row["composition_fingerprint_seen"] == "Yes" else "Exploratory"
        if missing:
            row["detail"] = "有训练中未见元素，结果仅供外推探索。"
        batch.append((row, x))
    return finish(rows, artifact(version), batch)


def rank_sites(records):
    columns = site_columns()
    index = coverage_index("oqmd")
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rows, batch = [], []
    for position, rec in enumerate(records, 1):
        formula = str(rec.get("formula") or "").strip()
        site_id = str(rec.get("site_id") or "").strip()
        row = base_row("v4", ts, position, formula=formula, site_id=site_id)
        rows.append(row)
        try:
            missing = set(columns) - rec.keys()
            extra = rec.keys() - set(columns) - {"formula", "site_id"}
            if missing or extra:
                detail = f"需要全部 133 个模型列，缺 {len(missing)} 列，多 {len(extra)} 列。"
                raise ValueError(detail)
            if any(isinstance(rec[c], bool) for c in columns):
                raise ValueError("特征必须是数值，布尔值无效。")
            values = [float(rec[c]) for c in columns]
            if not np.isfinite(values).all():
                raise ValueError("特征必须全为有限数值。")
            if formula:
                amounts = composition(formula)
                raw = np.array([float(rec[c]) for c in COLUMNS])
                if not np.allclose(raw, describe(formula), atol=1e-7, rtol=0):
                    raise ValueError("提供的化学式与记录中的 20 项组成统计不一致。")
                add_coverage(row, amounts, index)
        except (ValueError, TypeError, KeyError, IndexError, OverflowError) as exc:
            row.update(status="Invalid input", detail=str(exc))
            continue
        row["status"] = "Exploratory" if formula and row["composition_fingerprint_seen"] != "Yes" else "Predicted"
        if not formula:
            row["detail"] = "未提供化学式，三层组成覆盖无法核对。"
        row["site_features_json"] = json.dumps(dict(zip(columns, values)), separators=(",", ":"))
        batch.append((row, values))
    return finish(rows, artifact("v4"), batch)


def csv_records(text):
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff"), newline=""), strict=True)
    try:
        header = [col.strip() for col in next(reader)]
        if not all(header) or len(set(header)) != len(header):
            raise ValueError("CSV 列名不能为空或重复。")
        records = []
        for values in reader:
            if not values:
                continue
            record = dict(zip(header, values))
            if len(values) > len(header):
                record["__invalid_csv_row__"] = "字段数量超过表头。"
            records.append(record)
    except StopIteration as exc:
        raise ValueError("CSV 为空。") from exc
    except csv.Error as exc:
        raise ValueError(f"无法读取 CSV：{exc}") from exc
    return header, records


def formulas_from_csv(text):
    header, records = csv_records(text)
    if "formula" not in header:
        raise ValueError("CSV 需要一列名为 formula。")
    # Preserve blank or unroutable rows as invalid records in the batch.
    return [r.get("formula", "").strip() if "__invalid_csv_row__" not in r else "" for r in records]


def site_records(text, kind):
    if kind == "csv":
        return csv_records(text)[1]
    value = json.loads(text.lstrip("\ufeff"))
    records = [value] if isinstance(value, dict) else value
    if not isinstance(records, list) or not all(isinstance(row, dict) for row in records):
        raise ValueError("JSON 需为特征对象，或由多个特征对象组成的数组。")
    return records


def report_csv(rows, extra_columns=()):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, (*REPORT_COLUMNS, *extra_columns))
    writer.writeheader()
    for row in rows:
        safe = row.copy()
        # Neutralize spreadsheet formulas in user-controlled report text.
        for column in ("formula", "site_id", "detail"):
            value = safe[column]
            if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
                safe[column] = "'" + value
        writer.writerow(safe)
    return output.getvalue().encode("utf-8-sig")
