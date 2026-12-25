"""Uses the page in Chromium, on a desk and on a phone, and asks axe-core about it.

pip install playwright && playwright install chromium
python bench/check_page.py [axe.min.js] [--pictures]
"""

from __future__ import annotations

import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
CARD = """
  #ask fieldset, .examples, #ask > label, main > section, footer, #answer { display: none !important }
  main { padding: 0 28px } h1 { font-size: 46px; margin: 26px 0 16px; max-width: none } #line { font-size: 26px }
  .sheets { margin-top: 14px; grid-template-columns: 1fr 1fr; gap: 16px } .folder { order: 0 }
  .sheets table { font-size: 13.6px } .sheets th, .sheets td { padding-right: 12px }
"""


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_: object) -> None:
        pass


def use(page: Page, address: str) -> None:
    answer = page.locator("#answer")
    page.goto(address)
    expect(answer).to_contain_text("5 things do not arrive")
    expect(page.locator("#command")).to_have_text("rsync -aHAXS photos/ /backup/photos/")
    expect(page.locator("#others tbody tr")).to_have_count(7)

    page.get_by_role("button", name="cp -a src/* dst").click()
    expect(answer).to_have_text("1 thing does not arrive: hidden files.")
    expect(page.locator("#copy .gone")).to_have_count(1)
    page.get_by_role("button", name="cp -a src dst").click()
    expect(answer).to_have_text("Everything on the list arrives.")
    expect(page.locator("#copy .lost, #copy .gone")).to_have_count(0)
    expect(page.locator("#better")).to_be_hidden()

    page.get_by_label("an ordinary user").check()
    expect(answer).to_contain_text("the owner, capabilities")
    page.fill("#line", "sudo cp -a src dst")
    expect(answer).to_have_text("Everything on the list arrives.")
    expect(page.locator("#notes")).to_contain_text("because of the sudo")
    page.fill("#line", "cp -r src/* dst")
    expect(page.locator("#command")).to_have_text("cp -a src/. dst")
    page.fill("#line", "tar czf a.tgz src")
    expect(page.locator("#notes")).to_contain_text("tar -xf a.tar")
    page.fill("#line", "rsync --chmod=<img src=x> -a a b")
    expect(answer).to_contain_text("No answer: rsync")
    expect(page.locator("#sheets")).to_be_hidden()
    page.fill("#line", "cp a b")
    expect(answer).to_contain_text("leaves every folder out")
    page.fill("#line", "")
    expect(answer).to_have_text("Paste a command to see what it loses.")

    page.goto("about:blank")
    page.goto(f"{address}#run=zip+-r+a.zip+src&by=user")
    expect(page.get_by_label("an ordinary user")).to_be_checked()
    expect(page.locator("#line")).to_have_value("zip -r a.zip src")
    page.locator("#line").focus()
    page.keyboard.press("Tab")
    expect(page.get_by_label("an ordinary user")).to_be_focused()


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(ROOT / "site")))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_port}/"
    axe = [a for a in sys.argv[1:] if a.endswith(".js")]
    with sync_playwright() as play:
        browser = play.chromium.launch()
        for width, height in ((1280, 900), (390, 844), (320, 640)):
            page = browser.new_context(
                viewport={"width": width, "height": height}, bypass_csp=bool(axe)
            ).new_page()
            problems: list[str] = []
            page.on("pageerror", lambda e, p=problems: p.append(str(e)))
            page.on("console", lambda m, p=problems: m.type == "error" and p.append(m.text))
            page.on(
                "request",
                lambda r, p=problems: r.url.startswith((address, "data:")) or p.append(r.url),
            )
            use(page, address)
            assert page.evaluate("document.documentElement.scrollWidth") <= width, width
            if axe:
                page.add_script_tag(path=axe[0])
                found = page.evaluate(
                    "axe.run().then(r => r.violations.map(v => v.id + ' ' + v.nodes[0].html))"
                )
                assert not found, found
            assert not problems, problems
        if "--pictures" in sys.argv:
            page = browser.new_page(viewport={"width": 1200, "height": 630})
            page.goto(address + "#run=cp+-r+src/*+dst&by=user")
            page.wait_for_timeout(400)
            page.evaluate(
                "css => { const s = new CSSStyleSheet(); s.replaceSync(css); document.adoptedStyleSheets = [s]; }",
                CARD,
            )
            page.screenshot(path=str(ROOT / "site/card.png"))
            page = browser.new_page(viewport={"width": 1280, "height": 1165})
            page.goto(address + "#run=cp+-r+src/*+dst&by=user")
            page.wait_for_timeout(400)
            page.screenshot(path=str(ROOT / "docs/demo.png"))
        browser.close()
    print("the page works, and asked nobody but itself")


if __name__ == "__main__":
    main()
