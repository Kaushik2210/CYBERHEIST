"""Check that the browser version really plays: open a seed link, register, and reach the gauntlet.

Then reload with the network off (the saved copy must boot and remember the player), and open
the page at phone size (on-screen keys shown, nothing wider than the screen).

Runs a headless Chromium with Playwright (pip install playwright; playwright install chromium).
Usage: python tools/check_site.py URL [--tries N]
Exit code 0 means the game booted, was cross-origin isolated, took typed input and opened the seed.
"""
from __future__ import annotations

import argparse
import sys
import time

SEED = 46
BOOT_SECONDS = 180


def screen_text(page) -> str:
    return page.evaluate("[...document.querySelectorAll('.xterm-rows > div')].map(d => d.textContent).join('\\n')")


def wait_for_text(page, needle: str, seconds: float) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if needle in screen_text(page):
            return
        page.wait_for_timeout(500)
    raise AssertionError(f"never saw {needle!r} on the terminal. Last screen:\n{screen_text(page)[-1500:]}")


def check(url: str, channel: str | None = None) -> None:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=channel)
        page = browser.new_context().new_page()
        errors: list[str] = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(f"{url.rstrip('/')}/?seed={SEED}")
        # The first visit installs the service worker and reloads once; then Python boots.
        page.wait_for_selector('#status[data-state="ready"], #status[data-state="error"]', timeout=BOOT_SECONDS * 1000)
        state = page.get_attribute("#status", "data-state")
        assert state == "ready", f"the page reported an error: {page.text_content('#status-text')}"
        assert page.evaluate("crossOriginIsolated"), "the page isn't cross-origin isolated"
        wait_for_text(page, "alias>", 30)
        page.click(".xterm-helper-textarea", force=True)
        page.keyboard.type("Site_Check")
        page.keyboard.press("Enter")
        wait_for_text(page, "Identity Site_Check registered", 30)
        wait_for_text(page, f"Seed {SEED}", 30)
        assert not errors, f"page errors: {errors}"
        page.wait_for_timeout(2000)                    # let the save reach IndexedDB

        # Offline: the service worker's copy has to be enough, and the save has to survive.
        context = page.context
        context.set_offline(True)
        page.goto(f"{url.rstrip('/')}/")
        wait_ready(page)
        wait_for_text(page, "Welcome back, Site_Check", 30)
        context.set_offline(False)

        # A phone: touch screen, narrow viewport.
        phone = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        mobile = phone.new_page()
        mobile.goto(f"{url.rstrip('/')}/")
        wait_ready(mobile)
        assert mobile.is_visible("#keys"), "the on-screen keys aren't shown on a phone"
        overflow = mobile.evaluate("document.documentElement.scrollWidth - innerWidth")
        assert overflow <= 0, f"the page is {overflow}px wider than a phone screen"
        browser.close()


def wait_ready(page) -> None:
    page.wait_for_selector('#status[data-state="ready"], #status[data-state="error"]', timeout=BOOT_SECONDS * 1000)
    state = page.get_attribute("#status", "data-state")
    assert state == "ready", f"the page reported an error: {page.text_content('#status-text')}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("url")
    ap.add_argument("--channel", help="use an installed browser instead, e.g. chrome or msedge")
    ap.add_argument("--tries", type=int, default=1, help="retry this many times, 30 s apart (a new deploy can lag)")
    args = ap.parse_args(argv)
    for attempt in range(1, args.tries + 1):
        try:
            check(args.url, args.channel)
        except Exception as exc:  # report every failure the same way, then retry
            print(f"Attempt {attempt}/{args.tries} failed: {exc}", file=sys.stderr)
            if attempt < args.tries:
                time.sleep(30)
            continue
        print(f"OK: {args.url} boots, takes input, opens seed {SEED}, works offline and fits a phone.")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
