"""Check the local Streamlit workflow or the hosted page in a headless browser."""
import argparse
import csv
import math
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import urlopen

from playwright.sync_api import Error, TimeoutError, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
VIEWPORTS = ((1440, 960), (390, 844))
STREAMLIT_CLOUD_URL = "https://vacrank-oxide.streamlit.app/"
WORKBENCH_TITLE = "VacRank-Oxide | Pre-DFT Oxygen Vacancy Formation Energy Workbench"
WORKBENCH_TITLE_ZH = "VacRank-Oxide | DFT 前氧空位形成能筛选工作台"


def wait_for_server(server, url):
    deadline = time.monotonic() + 45
    while server.poll() is None and time.monotonic() < deadline:
        try:
            with urlopen(f"{url}/_stcore/health", timeout=1) as response:
                if response.status == 200:
                    return
        except (URLError, OSError):
            time.sleep(0.25)
    raise RuntimeError("Streamlit did not return HTTP 200 from its health endpoint")


def open_browser(chromium):
    try:
        return chromium.launch(channel="chrome", headless=True)
    except Error:
        return chromium.launch(channel="msedge", headless=True)


def verify_streamlit_cloud(browser, url=STREAMLIT_CLOUD_URL, timeout=75):
    chrome_version = browser.version.split(".")[0]
    user_agent = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        f"(KHTML, like Gecko) Chrome/{chrome_version}.0.0.0 Safari/537.36"
    )
    app_origin = urlsplit(url).netloc
    with browser.new_context(user_agent=user_agent) as context:
        page = context.new_page()
        deadline = time.monotonic() + timeout

        def remaining_ms():
            return max(1, (deadline - time.monotonic()) * 1000)

        page.goto(url, wait_until="commit", timeout=remaining_ms())
        wake_requested = False
        # Streamlit Cloud can put the application in a same-origin iframe.
        while time.monotonic() < deadline:
            for frame in page.frames:
                if urlsplit(frame.url).netloc != app_origin or frame.is_detached():
                    continue
                title = (frame.get_by_role("heading", name=WORKBENCH_TITLE_ZH, exact=True)
                         .or_(frame.get_by_role("heading", name=WORKBENCH_TITLE, exact=True)).first)
                if (title.is_visible()
                    and frame.locator("table.vr-table").is_visible()
                    and frame.get_by_test_id("stVegaLiteChart").locator("svg, canvas").first.is_visible()
                   ):
                    print(f"Streamlit Cloud rendered the title, result table and chart: {title.inner_text()}")
                    return
                wake = frame.get_by_role("button", name="Yes, get this app back up!", exact=True)
                if not wake_requested and wake.is_visible():
                    print("Streamlit Cloud is waking up. Waiting for the workbench title.", flush=True)
                    wake.click(timeout=remaining_ms())
                    wake_requested = True
            page.wait_for_timeout(min(250, remaining_ms()))
        raise TimeoutError(f"The workbench preview did not render within {timeout} seconds.")


def open_sidebar(page):
    expand = page.get_by_test_id("stExpandSidebarButton")
    if expand.is_visible():
        expand.click()
    return page.get_by_test_id("stSidebar")


def close_sidebar(page, narrow):
    collapse = page.get_by_test_id("stSidebarCollapseButton")
    if narrow and collapse.is_visible():
        collapse.click()


def switch_page(page, name, narrow=False):
    open_sidebar(page).get_by_text(name, exact=True).click()
    expect(page.get_by_role("heading", name=name, exact=True)).to_be_visible()
    expect(page.get_by_test_id("stException")).to_have_count(0)
    close_sidebar(page, narrow)


def verify_expert_site(page, narrow=False):
    switch_page(page, "专家位点精筛", narrow)
    page.get_by_role("button", name="填充并预测公开留出位点").click()
    table = page.get_by_role("table", name="筛选结果")
    expect(table.get_by_text("NaGdO2", exact=True)).to_be_visible()
    expect(table.get_by_text("6.8467", exact=True)).to_be_visible()
    expect(page.get_by_test_id("stException")).to_have_count(0)


def download_results(page, label="下载完整 CSV"):
    with page.expect_download() as downloaded:
        page.get_by_role("button", name=label).click()
    download = downloaded.value
    export = page.context.request.get(download.url)
    assert export.status == 200, f"CSV download returned HTTP {export.status}"
    assert export.body() == download.path().read_bytes(), "Downloaded CSV differs from the HTTP response"
    with download.path().open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def verify_viewport(browser, url, width, height):
    with browser.new_context(
        viewport={"width": width, "height": height}, accept_downloads=True,
    ) as context:
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)

        response = page.goto(url, wait_until="domcontentloaded")
        assert response is not None and response.status == 200, "Page did not return HTTP 200"
        table = page.get_by_role("table", name="筛选结果")
        expect(table.get_by_text("CeO2", exact=True)).to_be_visible(timeout=12000)
        expect(table.get_by_text("Ce0.95Sr0.05O2", exact=True)).to_be_visible()
        expect(table.locator("tbody tr")).to_have_count(2)
        expect(table.locator("summary")).to_have_count(2)
        expect(table.get_by_text("窗口内", exact=False).first).to_be_visible()
        expect(page.get_by_test_id("stVegaLiteChart").locator("svg, canvas").first).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "Page overflows its viewport"
        expect(table.locator("td.vr-num").first).to_have_css("text-align", "right")
        assert "monospace" in table.evaluate("(element) => getComputedStyle(element).fontFamily")

        narrow = width == 390
        edit = page.get_by_role("textbox", name="化学式，每行一个")
        edit.fill("CeO2\nTiO2")
        edit.press("Control+Enter")
        audit_zh = page.get_by_text("查看并导出完整批次", exact=True)
        audit_zh.click()
        expect(table.get_by_text("TiO2", exact=True)).to_be_visible()
        audit_zh.click()

        open_sidebar(page).get_by_text("EN", exact=True).click()
        expect(page.get_by_role("heading", name=WORKBENCH_TITLE, exact=True)).to_be_visible()
        sidebar = open_sidebar(page)
        expect(sidebar.get_by_role("heading", name="Global Screening Controls")).to_be_visible()
        expect(sidebar.get_by_text("Benchmark & Data Attribution", exact=True)).to_be_visible()
        upper = sidebar.locator(".st-key-energy_upper input")
        upper.fill("4.5")
        upper.press("Enter")
        slider = sidebar.locator(".st-key-window_top").get_by_role("slider")
        slider.press("Home")
        expect(slider).to_have_value("1")
        close_sidebar(page, narrow)
        expect(page.get_by_role("textbox", name="Formulas, One per Line")).to_have_value("CeO2\nTiO2")

        page.get_by_role("button", name="Run Public Doping Series").click()
        table = page.get_by_role("table", name="Screening Results")
        expect(page.get_by_text("Total candidates 9", exact=False)).to_be_visible()
        matched = download_results(page, "Download Matched CSV")
        assert matched and len(matched) < 9
        assert {row["target_window_match"] for row in matched} == {"Yes"}
        assert {(float(row["e_ov_min"]), float(row["e_ov_max"])) for row in matched} == {(0.0, 4.5)}
        page.get_by_text("Show and Export the Full Batch", exact=True).click()
        expect(table.locator("tbody tr")).to_have_count(9)
        expect(table.get_by_role("columnheader", name="Target Match")).to_be_visible()
        expect(table.locator(".vr-priority")).to_have_count(1)
        expect(table.get_by_text("Outside Window").first).to_be_visible()
        expect(table.get_by_text("In Window").first).to_be_visible()
        expect(page.get_by_role("heading", name="Candidate Ranking")).to_be_visible()
        rows = download_results(page, "Download Results CSV")
        assert len(rows) == 9 and all(row["model_version"] == "v5" for row in rows)
        assert {row["target_window_match"] for row in rows} == {"Yes", "No"}
        assert all(float(row["target_max_eV_per_O"]) == 4.5 and row["top_n_highlight"] == "1" for row in rows)
        assert sum(row["target_priority"] == "1" for row in rows) == 1

        upper = open_sidebar(page).locator(".st-key-energy_upper input")
        upper.fill("3")
        upper.press("Enter")
        close_sidebar(page, narrow)
        expect(page.get_by_text("Total candidates 9 · Matched 0 · Excluded 9", exact=True)).to_be_visible()
        card = page.locator(".st-key-energy_empty")
        expect(card.get_by_text("The current E_ov upper bound is too strict.", exact=False)).to_be_visible()
        expect(card).to_have_css("background-color", "rgb(255, 255, 255)")
        expect(page.get_by_test_id("stVegaLiteChart")).to_have_count(0)
        expect(table).to_have_count(0)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "Empty state overflows"
        card.get_by_role("button", name="Clear Filters").click()
        expect(page.get_by_text("Total candidates 9 · Matched 9 · Excluded 0", exact=True)).to_be_visible()
        expect(table.locator("tbody tr")).to_have_count(9)
        cleared = download_results(page, "Download Results CSV")
        assert all(row["e_ov_min"] == row["e_ov_max"] == "None" for row in cleared)

        for lower_bound, upper_bound, message in (
            ("6", "", "The current E_ov lower bound is too high. No candidates match."),
            ("4.4", "4.5", "The E_ov interval contains no candidates. Adjust the bounds."),
        ):
            sidebar = open_sidebar(page)
            for field, value in (("upper", upper_bound), ("lower", lower_bound)):
                bound = sidebar.locator(f".st-key-energy_{field} input")
                bound.fill(value)
                bound.press("Enter")
            close_sidebar(page, narrow)
            expect(card.locator("strong")).to_have_text(message)
            expect(card.locator("strong")).to_have_count(1)
            expect(card).to_have_css("background-color", "rgb(255, 255, 255)")
            expect(page.get_by_test_id("stVegaLiteChart")).to_have_count(0)
            expect(table).to_have_count(0)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "Empty state overflows"
            card.get_by_role("button", name="Clear Filters").click()
            expect(table.locator("tbody tr")).to_have_count(9)

        switch_page(page, "Benchmark & Data Attribution", narrow)
        expect(page.get_by_role("heading", name="Grouped Validation Results")).to_be_visible()
        open_sidebar(page).get_by_text("中文", exact=True).click()
        expect(page.get_by_role("heading", name="基准评测与数据署名", exact=True)).to_be_visible()
        close_sidebar(page, narrow)
        switch_page(page, "化学式批量初筛", narrow)
        page.get_by_text("上传 CSV", exact=True).click()
        upload = page.get_by_test_id("stFileUploaderDropzone")
        expect(upload).to_be_visible()
        assert upload.locator("button").evaluate(
            '(element) => getComputedStyle(element, "::after").content'
        ) == '"选择文件"'
        upload.locator('input[type="file"]').set_input_files({
            "name": "sample.csv", "mimeType": "text/csv", "buffer": b"formula\nZrO2\n",
        })
        expect(page.get_by_role("table", name="筛选结果").get_by_text("ZrO2", exact=True)).to_be_visible()
        verify_expert_site(page, narrow)
        site_rows = download_results(page)
        assert len(site_rows) == 1 and site_rows[0]["model_version"] == "v4", "CSV lacks the v4 result"
        assert site_rows[0]["site_id"] == "public-example-01", "CSV lacks the public site identifier"
        assert math.isclose(float(site_rows[0]["predicted_eV_per_O"]), 6.846722020193255)
        assert site_rows[0]["target_window_match"] == "No"
        assert not errors, "\n".join(errors)
        print(f"{width}x{height}: zero-click preview, live input, bilingual pages, screening and v4/v5 CSV HTTP 200")


def main():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryFile() as log:
        server = subprocess.Popen(
            [sys.executable, "-m", "streamlit", "run", "app.py",
             "--server.address", "127.0.0.1", "--server.port", str(port),
             "--server.headless", "true", "--browser.gatherUsageStats", "false"],
            cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            wait_for_server(server, url)
            with sync_playwright() as playwright:
                with open_browser(playwright.chromium) as browser:
                    for viewport in VIEWPORTS:
                        verify_viewport(browser, url, *viewport)
        except Exception:
            log.seek(0)
            print(log.read().decode(errors="replace"), file=sys.stderr)
            raise
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--streamlit-cloud", action="store_true", help="check the hosted workbench preview")
    if parser.parse_args().streamlit_cloud:
        try:
            with sync_playwright() as playwright:
                with open_browser(playwright.chromium) as browser:
                    verify_streamlit_cloud(browser)
        except Error as error:
            print(f"Streamlit Cloud rendering unconfirmed: {str(error).splitlines()[0]}", file=sys.stderr)
            sys.exit(1)
    else:
        main()
