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
                title = frame.get_by_role("heading", name=WORKBENCH_TITLE, exact=True)
                if title.is_visible():
                    print(f"Streamlit Cloud rendered the workbench title: {WORKBENCH_TITLE}")
                    return
                wake = frame.get_by_role("button", name="Yes, get this app back up!", exact=True)
                if not wake_requested and wake.is_visible():
                    print("Streamlit Cloud is waking up. Waiting for the workbench title.", flush=True)
                    wake.click(timeout=remaining_ms())
                    wake_requested = True
            page.wait_for_timeout(min(250, remaining_ms()))
        raise TimeoutError(f"The workbench title did not appear within {timeout} seconds.")


def switch_page(page, name, narrow=False):
    expand = page.get_by_test_id("stExpandSidebarButton")
    if expand.is_visible():
        expand.click()
    sidebar = page.get_by_test_id("stSidebar")
    sidebar.get_by_text(name, exact=True).click()
    expect(page.get_by_role("heading", name=name, exact=True)).to_be_visible()
    expect(page.get_by_test_id("stException")).to_have_count(0)
    collapse = page.get_by_test_id("stSidebarCollapseButton")
    if narrow and collapse.is_visible():
        collapse.click()


def verify_expert_site(page, narrow=False):
    switch_page(page, "专家位点精筛", narrow)
    page.get_by_role("button", name="填充并预测公开留出位点").click()
    table = page.get_by_role("table", name="筛选结果")
    expect(table.get_by_text("NaGdO2", exact=True)).to_be_visible()
    expect(table.get_by_text("6.8467", exact=True)).to_be_visible()
    expect(page.get_by_test_id("stException")).to_have_count(0)


def download_results(page):
    with page.expect_download() as downloaded:
        page.get_by_role("button", name="下载完整 CSV").click()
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
        page.get_by_role("button", name="运行公开掺杂梯度示例").click()
        table = page.get_by_role("table", name="筛选结果")
        expect(table.get_by_text("CeO2", exact=True)).to_be_visible()
        expect(page.get_by_test_id("stVegaLiteChart").locator("svg, canvas").first).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "Page overflows its viewport"
        expect(table.locator("td.vr-num").first).to_have_css("text-align", "right")
        assert "monospace" in table.evaluate("(element) => getComputedStyle(element).fontFamily")

        rows = download_results(page)
        assert rows and any(row["formula"] == "CeO2" for row in rows), "CSV lacks demo results"
        assert all(row["model_version"] == "v5" and math.isfinite(float(row["predicted_eV_per_O"]))
                   for row in rows), "CSV contains invalid predictions"
        expect(page.get_by_test_id("stException")).to_have_count(0)
        narrow = width == 390
        verify_expert_site(page, narrow)
        site_rows = download_results(page)
        assert len(site_rows) == 1 and site_rows[0]["model_version"] == "v4", "CSV lacks the v4 result"
        assert site_rows[0]["site_id"] == "public-example-01", "CSV lacks the public site identifier"
        assert math.isclose(float(site_rows[0]["predicted_eV_per_O"]), 6.846722020193255)
        switch_page(page, "Benchmark & Data Attribution", narrow)
        expect(page.get_by_role("heading", name="分组验证结果")).to_be_visible()
        assert not errors, "\n".join(errors)
        print(f"{width}x{height}: all three pages passed; v5 and v4 CSV HTTP 200, no browser errors")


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
    parser.add_argument("--streamlit-cloud", action="store_true", help="check the hosted workbench title")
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
