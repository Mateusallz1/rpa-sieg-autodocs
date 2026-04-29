from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import BrowserContext, Page, sync_playwright


PERFIL_PADRAO = Path("data/chrome-profile")


@contextmanager
def abrir_browser(perfil: Path = PERFIL_PADRAO, headless: bool = False):
    perfil.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        ctx: BrowserContext = pw.chromium.launch_persistent_context(
            user_data_dir=str(perfil),
            channel="chrome",
            headless=headless,
            viewport={"width": 1366, "height": 820},
            args=["--disable-blink-features=AutomationControlled"],
        )
        page: Page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            yield ctx, page
        finally:
            ctx.close()
