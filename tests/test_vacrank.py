import csv
import hashlib
import io
import json
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

from vacrank import (ASSETS, composition, fingerprint, formulas_from_csv, rank_formulas,
                     rank_sites, report_csv, site_records)

ROOT = Path(__file__).resolve().parents[1]


class InferenceTest(unittest.TestCase):
    def test_oqmd_parity_and_coverage(self):
        rows = rank_formulas(["CeO2", "Ce2O4", "Ce0.95Fe0.05O2", "CeFeO3", "Ce0.95Ca0.05O2"], "v5")
        by_formula = {r["formula"]: r for r in rows}
        self.assertAlmostEqual(by_formula["CeO2"]["predicted_eV_per_O"], 4.58336922365752, places=10)
        self.assertAlmostEqual(by_formula["Ce0.95Fe0.05O2"]["predicted_eV_per_O"], 4.2358103418546165, places=10)
        self.assertAlmostEqual(by_formula["Ce0.95Ca0.05O2"]["predicted_eV_per_O"], 4.7586447362865085, places=10)
        self.assertEqual(by_formula["CeO2"]["normalized_composition_fingerprint"],
                         by_formula["Ce2O4"]["normalized_composition_fingerprint"])
        self.assertEqual(by_formula["Ce0.95Fe0.05O2"]["chemical_system_seen"], "Yes")
        self.assertEqual(by_formula["Ce0.95Fe0.05O2"]["composition_fingerprint_seen"], "No")
        self.assertEqual(by_formula["CeFeO3"]["composition_fingerprint_seen"], "Yes")
        self.assertEqual(by_formula["CeO2"]["chemical_system_seen"], "No")
        self.assertEqual(fingerprint(composition("Ce0.1Ce0.2O0.6")), fingerprint(composition("CeO2")))

    def test_kumagai_csv_row_isolation_and_export(self):
        formulas = formulas_from_csv("\ufeffformula,comment\r\nCeO2,first\r\nCe0.95Co0.05O2,missing\r\nTiO2,known\r\n=1+1,bad\r\n")
        rows = rank_formulas(formulas, "v6")
        self.assertEqual([r["formula"] for r in rows], ["TiO2", "CeO2", "Ce0.95Co0.05O2", "=1+1"])
        self.assertAlmostEqual(rows[0]["predicted_eV_per_O"], 5.378414039819023, places=10)
        self.assertAlmostEqual(rows[1]["predicted_eV_per_O"], 5.567330033286391, places=10)
        self.assertEqual((rows[2]["status"], rows[2]["unseen_elements"]), ("Out-of-Scope", "Co"))
        self.assertEqual(rows[3]["status"], "Invalid input")
        exported = list(csv.DictReader(io.StringIO(report_csv(rows).decode("utf-8-sig"))))
        self.assertEqual(exported[-1]["formula"], "'=1+1")
        self.assertEqual(exported[2]["predicted_eV_per_O"], "")
        self.assertEqual(exported[0]["timestamp_utc"][-6:], "+00:00")
        self.assertEqual(exported[0]["composition_fingerprint_seen"], "Yes")

    def test_site_json_and_csv_parity_and_invalid_row(self):
        raw = (ASSETS / "example_site.json").read_text(encoding="utf-8")
        example = site_records(raw, "json")[0]
        output = io.StringIO(newline="")
        writer = csv.DictWriter(output, list(example))
        writer.writeheader()
        writer.writerow(example)
        records = site_records(output.getvalue(), "csv")
        rows = rank_sites([example, *records, dict(example, electronegativity_1stNN="inf")])
        for row in rows[:2]:
            self.assertAlmostEqual(row["predicted_eV_per_O"], 6.846722020193255, places=10)
            self.assertEqual(row["formula"], "NaGdO2")
            self.assertEqual(len(json.loads(row["site_features_json"])), 133)
        self.assertIsNone(rows[2]["predicted_eV_per_O"])
        self.assertEqual(rows[2]["status"], "Invalid input")
        self.assertEqual(rank_sites([{k: v for k, v in example.items() if k != "formula"}])[0]["elements_seen"], "Unknown")

    def test_bundled_asset_manifest(self):
        index = json.loads((ASSETS / "manifest.json").read_bytes())
        for file, expected in index["files_sha256"].items():
            self.assertEqual(hashlib.sha256((ASSETS / file).read_bytes()).hexdigest(), expected, file)


class AppSmokeTest(unittest.TestCase):
    def test_demo_site_and_methods_navigation(self):
        at = AppTest.from_file(str(ROOT / "app.py")).run(timeout=30)
        self.assertFalse(at.exception)
        self.assertTrue(any("Pre-DFT Oxygen Vacancy Formation Energy Workbench" in el.proto.body
                            for el in at.get("html")))
        at.selectbox(key="formula_model").set_value("v6").run(timeout=30)
        at.button[0].click().run(timeout=30)
        self.assertFalse(at.exception)
        table = next(el.proto.body for el in at.get("html") if '<table class="vr-table"' in el.proto.body)
        self.assertEqual(table.count("<tr>"), 10)
        self.assertIn("● Exact Composition", table)
        self.assertIn("▲ Known System", table)
        self.assertIn("■ Element-Only / Extrapolation", table)
        self.assertIn("[Out-of-Scope]", table)
        self.assertIn("训练集精确匹配", table)
        self.assertIn("同体系训练组成", table)
        chart = json.loads(at.get("vega_lite_chart")[0].proto.spec)
        self.assertEqual(chart["encoding"]["x"]["title"], "Predicted E_ov (eV/O)")
        self.assertFalse(chart["config"]["axis"]["grid"])
        self.assertTrue(at.get("download_button"))
        at.sidebar.radio[0].set_value("专家位点精筛").run(timeout=30)
        at.button[0].click().run(timeout=30)
        self.assertFalse(at.exception)
        table = next(el.proto.body for el in at.get("html") if '<table class="vr-table"' in el.proto.body)
        self.assertIn('class="vr-num">6.8467</td>', table)
        self.assertIn("public-example-01", table)
        at.sidebar.radio[0].set_value("Benchmark & Data Attribution").run(timeout=30)
        self.assertFalse(at.exception)
        self.assertTrue(any("CC BY 4.0" in block.value for block in at.markdown))


if __name__ == "__main__":
    unittest.main()
