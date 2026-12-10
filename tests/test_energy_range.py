import csv
import io
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

from energy_range import RANGE_REPORT_COLUMNS, parse_energy_bounds, select_energy_rows
from report_export import encode_report
from vacrank import REPORT_COLUMNS, rank_formulas


class EnergyRangeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rank_formulas(["CeO2", "Ce0.95Sr0.05O2", "bad"], "v5")
        cls.low, cls.high = (row["predicted_eV_per_O"] for row in cls.rows[:2])

    def test_inclusive_and_single_sided_bounds(self):
        cases = ((self.low, self.high, 2), (None, self.low, 1), (self.high, None, 1))
        for lower, upper, count in cases:
            with self.subTest(lower=lower, upper=upper):
                _, hits = select_energy_rows(self.rows, lower, upper, 3)
                self.assertEqual(len(hits), count)
                self.assertTrue(all(row["target_window_match"] == "Yes" for row in hits))
        self.assertEqual(parse_energy_bounds("1", " "), ((1.0, None), {}))
        self.assertEqual(parse_energy_bounds("", "5"), ((None, 5.0), {}))

    def test_unbounded_and_no_matches(self):
        self.assertEqual(parse_energy_bounds(" ", ""), ((None, None), {}))
        complete, unbounded = select_energy_rows(self.rows, None, None, 3)
        self.assertEqual(unbounded, complete)
        self.assertEqual(len(unbounded), 3)
        _, empty = select_energy_rows(self.rows, 0, 3, 3)
        self.assertEqual(empty, [])

    def test_invalid_bounds(self):
        for lower, upper, error in (
            ("6", "5", {"upper": "bound_order"}),
            ("abc", "5", {"lower": "bound_finite"}),
            ("0", "inf", {"upper": "bound_finite"}),
            ("NaN", "-2", {"lower": "bound_finite", "upper": "bound_nonnegative"}),
        ):
            with self.subTest(lower=lower, upper=upper):
                self.assertEqual(parse_energy_bounds(lower, upper), (None, error))

    def test_export_appends_context_and_preserves_reference(self):
        _, hits = select_energy_rows(self.rows, None, self.low, 3)
        report = encode_report(hits, (*REPORT_COLUMNS, *RANGE_REPORT_COLUMNS)).decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(report))
        self.assertEqual(reader.fieldnames[:len(REPORT_COLUMNS)], list(REPORT_COLUMNS))
        self.assertEqual(reader.fieldnames[-2:], ["e_ov_min", "e_ov_max"])
        (row,) = list(reader)
        self.assertEqual(row["e_ov_min"], "None")
        self.assertEqual(float(row["e_ov_max"]), self.low)
        self.assertEqual(row["dft_reference"], hits[0]["dft_reference"])
        self.assertEqual(row["timestamp_utc"], hits[0]["timestamp_utc"])

    def test_empty_state_copy_distinguishes_energy_bounds(self):
        cases = (
            ("5", "", "当前 E_ov 下限过高，没有候选命中。",
             "The current E_ov lower bound is too high. No candidates match."),
            ("", "4", "当前 E_ov 上限过严，没有候选命中。",
             "The current E_ov upper bound is too strict. No candidates match."),
            ("4.3", "4.5", "当前 E_ov 区间与候选无交集，请调整上下限。",
             "The E_ov interval contains no candidates. Adjust the bounds."),
        )
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run()
        for lower, upper, chinese, english in cases:
            app.text_input(key="energy_lower").set_value(lower)
            app.text_input(key="energy_upper").set_value(upper)
            for language, expected in (("zh", chinese), ("en", english)):
                with self.subTest(lower=lower, upper=upper, language=language):
                    app.radio(key="work_language").set_value(language).run()
                    visible = [item.value for item in app.markdown]
                    explanations = {f"**{message}**" for case in cases for message in case[2:]}
                    self.assertEqual(explanations.intersection(visible), {f"**{expected}**"})
                    self.assertFalse(app.get("vega_lite_chart"))
                    self.assertFalse(app.exception)

    def test_model_switch_empty_clear_and_invalid_do_not_show_stale_results(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run()
        app.text_input(key="energy_upper").set_value("4.5").run()
        self.assertIn("候选总数 2 · 命中 1 · 筛除 1", [item.value for item in app.caption])
        app.selectbox(key="formula_model").set_value("v6").run()
        self.assertEqual(app.text_input(key="energy_upper").value, "4.5")
        self.assertEqual(app.text_input(key="energy_lower").value, "0.0")
        self.assertEqual(app.session_state.formula_result[0]["model_version"], "v6")
        self.assertIn("候选总数 2 · 命中 0 · 筛除 2", [item.value for item in app.caption])
        self.assertFalse(app.get("vega_lite_chart"))
        self.assertFalse(app.get("download_button"))
        app.button(key="clear_energy_range").click().run()
        self.assertEqual(app.text_input(key="energy_upper").value, "")
        self.assertEqual(app.text_input(key="energy_lower").value, "")
        self.assertIn("候选总数 2 · 命中 2 · 筛除 0", [item.value for item in app.caption])
        self.assertTrue(app.get("vega_lite_chart"))
        snapshot = app.session_state.formula_snapshot
        app.text_input(key="energy_lower").set_value("-1").run()
        app.selectbox(key="formula_model").set_value("v5").run()
        self.assertEqual(app.session_state.formula_snapshot, snapshot)
        self.assertFalse(app.get("vega_lite_chart"))
        self.assertFalse(app.get("download_button"))
        self.assertEqual([item.value for item in app.error], ["请输入非负数。"])
        self.assertFalse(app.exception)
