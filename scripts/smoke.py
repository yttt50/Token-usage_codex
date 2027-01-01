"""Exercise both languages, CSV exports and the packaged snapshot in Edge."""

import csv
import io
import os
import subprocess
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

import panel
from scripts import build_demo, build_release


def export(page):
    with page.expect_download() as download:
        page.click("#csv")
    text = download.value.path().read_text(encoding="utf-8-sig")
    return list(csv.reader(io.StringIO(text)))


def check_views(page, total):
    page.click("#cards button:last-child")
    for view in range(1, 6):
        page.click(f"#view button:nth-child({view})")
        table = export(page)
        assert sum(int(row[1]) for row in table[1:]) == total
        for row in table[1:]:
            assert int(row[1]) == int(row[2]) + int(row[4]) + int(row[6])
            assert 0 <= int(row[3]) <= int(row[2])
            assert 0 <= int(row[5]) <= int(row[4])


def test_dashboard(browser, path, expected, demo):
    page = browser.new_page(locale="zh-CN")
    errors, requests = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda request: requests.append(request.url))
    page.goto(path.as_uri())
    page.wait_for_selector(".card", timeout=10000)
    assert page.is_visible("#demo") == demo
    assert not page.is_visible("#refresh")
    assert page.inner_text("h1") == "Token 用量"
    check_views(page, expected)
    page.click("#week")
    page.select_option("#method", "compact")
    before = page.input_value("#start"), page.inner_text("#scope").split()[1]
    page.click("#language")
    page.wait_for_function('document.documentElement.lang === "en"')
    assert page.inner_text("h1") == "Token usage"
    assert page.input_value("#start") == before[0]
    assert before[1] in page.inner_text("#scope")
    assert page.input_value("#method") == "compact"
    page.click("#reset")
    check_views(page, expected)
    page.click("#audit")
    assert "Subtotals match" in page.inner_text("#reviewbody")
    page.click("#review button")
    page.click("#calendar")
    page.locator('#matrix button[data-l="5"]').first.click()
    assert page.locator("#plot .bar").count() == 24
    page.click("#theme")
    page.set_viewport_size({"width": 360, "height": 800})
    assert page.evaluate("document.body.scrollWidth <= window.innerWidth")
    allowed = {path.as_uri()}
    if demo:
        allowed.add(build_demo.OUTPUT.as_uri())
    assert set(requests) <= allowed, requests
    assert not errors, errors
    page.close()


def main():
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        root = Path(tmp)
        (root / "sessions").mkdir()
        (root / "archived_sessions").mkdir()
        expected = build_demo.create_sample(root)
        snapshot = root / "snapshot.html"
        subprocess.run(
            [build_release.DIST / build_release.EXE, "--snapshot", snapshot],
            env={**os.environ, "CODEX_HOME": str(root)},
            check=True,
            timeout=90,
        )
        browser = pw.chromium.launch(channel="msedge", headless=True)
        try:
            test_dashboard(browser, panel.TEMPLATE, expected, demo=True)
            test_dashboard(browser, snapshot, expected, demo=False)
        finally:
            browser.close()
    print("Edge checks passed for the demo and the Windows snapshot")


if __name__ == "__main__":
    main()
