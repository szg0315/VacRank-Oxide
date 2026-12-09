"""Rebuild the release assets from the existing, locally trained project."""
import argparse
import csv
import hashlib
import json
import shutil
import sys
from fractions import Fraction
from itertools import combinations
from pathlib import Path

import joblib
import numpy as np

from export_models import export_models

# Allow running this maintenance entry point from any current directory.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vacrank import (ASSETS, COLUMNS, PROPERTIES, Element, composition,
                     composition_stats, element_tables, fingerprint)

TOL = 1e-7


def read_json(path):
    return json.loads(path.read_bytes())


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def check_hash(path, expected):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"Source file checksum mismatch: {path.name}")


def reconstruct(stats, count, tables):
    lo, hi = stats[:, 0], stats[:, 1]
    first, last = np.rint([lo[0], hi[0]]).astype(int) - 1
    middle = [i for i in range(first + 1, last)
              if np.all(tables[i] >= lo - TOL) and np.all(tables[i] <= hi + TOL)]
    matches = {}
    for indices in combinations(middle, count - 2):
        ids = (first, *indices, last)
        values = tables[list(ids)]
        if not np.allclose(values.min(axis=0), lo, atol=TOL, rtol=0):
            continue
        if not np.allclose(values.max(axis=0), hi, atol=TOL, rtol=0):
            continue
        matrix = np.vstack((np.ones(count), values.T))
        weights, _, rank, _ = np.linalg.lstsq(matrix, np.r_[1, stats[:, 3]], rcond=None)
        if rank != count or np.min(weights) <= 0:
            continue
        ratios = [Fraction(float(w)).limit_denominator(4096) for w in weights]
        if sum(ratios) != 1 or min(ratios) <= 0:
            continue
        if not np.allclose(composition_stats(values, np.array(ratios, dtype=float)), stats, atol=TOL, rtol=0):
            continue
        amounts = {Element.from_Z(i + 1).symbol: v for i, v in zip(ids, ratios)}
        matches[fingerprint(amounts)] = amounts
    if len(matches) != 1:
        raise ValueError(f"Expected one normalized composition, got {len(matches)}")
    return next(iter(matches.values()))


def index_from(amounts_list):
    return dict(
        elements=sorted({e for amounts in amounts_list for e in amounts}),
        systems=sorted({"-".join(sorted(amounts)) for amounts in amounts_list}),
        compositions=sorted({fingerprint(amounts) for amounts in amounts_list}),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path, help="Root of the existing oxide prediction project")
    source = parser.parse_args().source.resolve()
    v4 = source / "氧空位_轻量模型_v4"
    v5 = source / "氧空位_化学式初筛_v5"
    v6 = source / "氧空位_双数据源_v6"
    kumagai = source / "外部候选_Kumagai2021"
    tables = kumagai / "Magpie属性参考"
    oqmd_csv = source / "公开氧空位数据_Zenodo10028980" / "Data.csv"
    kumagai_csv = kumagai / "charge0.csv"
    check_hash(oqmd_csv, "e7dc2b06de60df54edcf7ff4dca1d36a301e0ac03f06b130282c9a4a732e1e08")
    check_hash(kumagai_csv, "12f2f270127f98be9f1dc5e73619f1c995ab21b71f3a94493081d5890f37e596")
    magpie_meta = read_json(tables / "数据来源.json")
    (ASSETS / "magpie").mkdir(parents=True, exist_ok=True)
    for name in PROPERTIES:
        file = tables / f"{name}.table"
        check_hash(file, magpie_meta["files"][name]["sha256"])
        shutil.copyfile(file, ASSETS / "magpie" / file.name)
    write_json(ASSETS / "magpie" / "source.json", magpie_meta)

    old_holdout = {r["parent_id"] for r in read_json(v5 / "结果.json")["holdout_predictions"]}
    if len(old_holdout) != 232:
        raise ValueError("Unexpected OQMD holdout parent count")
    v4_result = read_json(v4 / "结果.json")
    v4_holdout = {r["parent_id"] for r in v4_result["predictions"]}
    if v4_holdout != old_holdout:
        raise ValueError("v4 and v5 training coverage must use the same parent split.")
    lookup = element_tables()
    counts = {}
    example_parent = v4_result["predictions"][0]["parent_id"]
    for_example = None
    with oqmd_csv.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            pid = row["OQMD_ID_pristine"].split("_")[0]
            if pid in counts or (pid in old_holdout and pid != example_parent):
                continue
            stats = np.array([float(row[c]) for c in COLUMNS]).reshape(4, 5)
            amounts = reconstruct(stats, int(float(row["0-norm"])), lookup)
            if pid == example_parent:
                for_example = amounts
            else:
                counts[pid] = amounts
    if len(counts) != 925 or for_example is None:
        raise ValueError("Unexpected OQMD coverage or example size")
    write_json(ASSETS / "oqmd_coverage.json", dict(
        parents=925, source="Baldassarri Zenodo 10028980",
        method="Unique rational composition matching 20 Magpie statistics per training parent",
        **index_from(list(counts.values())),
    ))

    with kumagai_csv.open(encoding="utf-8-sig", newline="") as file:
        formulas = sorted({r["formula"] for r in csv.DictReader(file)})
    kumagai_index = index_from([composition(f) for f in formulas])
    expected = joblib.load(v6 / "模型.joblib")
    if set(kumagai_index["elements"]) != set(expected["elements"]) or set(kumagai_index["systems"]) != set(expected["systems"]):
        raise ValueError("Kumagai CSV and trained bundle coverage differ")
    if set(kumagai_index["compositions"]) != {fingerprint(composition(f)) for f in expected["compositions"]}:
        raise ValueError("Kumagai trained compositions differ")
    write_json(ASSETS / "kumagai_coverage.json", dict(
        compositions_count=len(kumagai_index["compositions"]),
        source="Kumagai oxygen_vacancies_db charge0.csv",
        method="Exact normalized fractions from source formulas",
        **kumagai_index,
    ))

    example = read_json(v4 / "示例输入.json")
    from pymatgen.core import Composition
    reduced = Composition({e: float(x) for e, x in for_example.items()}).get_integer_formula_and_factor()[0]
    example = dict(site_id="public-example-01", formula=reduced, **example)
    write_json(ASSETS / "example_site.json", example)
    models = {"v4": v4 / "训练模型.joblib", "v5": v5 / "模型.joblib", "v6": v6 / "模型.joblib"}
    for version, path in models.items():
        shutil.copyfile(path, ASSETS / f"{version}.joblib")
    export_models(ASSETS)
    write_json(ASSETS / "manifest.json", {
        "dataset_doi_oqmd": "10.5281/zenodo.10028980",
        "dataset_repo_kumagai": "https://github.com/kumagai-group/oxygen_vacancies_db",
        "dataset_kumagai_commit": read_json(kumagai / "来源与字段.json")["commit"],
        "files_sha256": {path.relative_to(ASSETS).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                         for path in sorted(ASSETS.rglob("*")) if path.is_file() and path.name != "manifest.json"},
    })
    print("Packaged 3 models, 925 OQMD training parents and "
          f"{len(kumagai_index['compositions'])} Kumagai training compositions.")
    print(f"Public example composition: {reduced}; expected eV/O: {v4_result['predictions'][0]['predicted_ev']}")


if __name__ == "__main__":
    main()
