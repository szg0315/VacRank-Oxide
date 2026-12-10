"""Localized energy-range messages, with the original workbench strings as fallback."""

from workbench_text import text as workbench_text

TEXT = {
    "unbounded": ("不限", "Unbounded"),
    "bound_finite": ("请输入有限数字。", "Enter a finite number."),
    "bound_nonnegative": ("请输入非负数。", "Enter a nonnegative number."),
    "bound_order": ("上限不得小于下限。", "The upper bound must be at least the lower bound."),
    "range_summary": ("候选总数 {total} · 命中 {hits} · 筛除 {excluded}", "Total candidates {total} · Matched {hits} · Excluded {excluded}"),
    "range_empty_upper": ("当前 E_ov 上限过严，没有候选命中。", "The current E_ov upper bound is too strict. No candidates match."),
    "range_empty_lower": ("当前 E_ov 下限过高，没有候选命中。", "The current E_ov lower bound is too high. No candidates match."),
    "range_empty_gap": ("当前 E_ov 区间与候选无交集，请调整上下限。", "The E_ov interval contains no candidates. Adjust the bounds."),
    "range_empty": ("当前 E_ov 区间内没有候选命中。", "No candidates match the current E_ov bounds."),
    "range_empty_help": ("可放宽上限或调整下限，也可切换 DFT 口径。", "Raise the upper bound or adjust the lower bound. You can also switch the DFT reference."),
    "clear_range": ("清除筛选", "Clear Filters"),
    "full_batch": ("查看并导出完整批次", "Show and Export the Full Batch"),
    "download_filtered": ("下载命中 CSV", "Download Matched CSV"),
}


def text(language, key, **values):
    if key not in TEXT:
        return workbench_text(language, key, **values)
    label = TEXT[key][language == "en"]
    return label.format(**values) if values else label
