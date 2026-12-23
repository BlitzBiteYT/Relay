"""Private, operator-configured browser checks for single-code forms."""
import json
import shutil
from urllib.parse import urlsplit

from playwright.async_api import async_playwright, Error, TimeoutError

from registration import register, validate_signup

DEFAULT = 'input[autocomplete="one-time-code"], input[name="code"], input[name="otp"], input[name="verification_code"], input#verificationCode, input#code, input#otp'


def load_sites(path):
    if not path.exists():
        return {}
    sites = json.loads(path.read_text())
    if not isinstance(sites, dict):
        raise ValueError("Expected a JSON object in sites.json")
    for name, site in sites.items():
        url = urlsplit(site["url"])
        if not (name.strip() and url.scheme == "https" and url.hostname
                and not url.username and not url.password
                and isinstance(site.get("selector", DEFAULT), str)):
            raise ValueError("Use named HTTPS test pages without credentials.")
        if "signup" in site:
            validate_signup(site["signup"])
    return sites


async def inspect_form(page, site):
    origin = urlsplit(site["url"])[:2]

    async def restrict(route):
        request = route.request
        if request.method == "GET" and urlsplit(request.url)[:2] == origin:
            await route.continue_()
        else:
            await route.abort()

    await page.context.route("**/*", restrict)
    await page.context.route_web_socket("**/*", lambda ws: ws.close())
    response = await page.goto(site["url"], wait_until="domcontentloaded", timeout=12000)
    if not response or not response.ok:
        return f"Page returned HTTP {response.status}" if response else "No response"
    fields = page.locator(site.get("selector", DEFAULT)).filter(visible=True)
    try:
        await fields.first.wait_for(timeout=5000)
    except TimeoutError:
        return "No visible code field. Check the selector and page prerequisites."
    count = await fields.count()
    if count != 1:
        return f"Expected one visible field, found {count}."
    if not await fields.is_editable(timeout=2000):
        return "Code field is disabled or read-only."
    return "Passed · one visible, editable code field"


async def check_site(site, details=None):
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                executable_path=shutil.which("chromium"), chromium_sandbox=True
            )
            try:
                page = await browser.new_page(service_workers="block")
                if "signup" in site:
                    return await register(page, site, site.get("selector", DEFAULT), details)
                return await inspect_form(page, site)
            finally:
                await browser.close()
    except Error:
        return "Browser check failed. Check Chromium, HTTPS, redirects and selector."
